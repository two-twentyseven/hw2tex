"""Command line: read a homework PDF and a textbook PDF, write LaTeX."""

from __future__ import annotations

import argparse
import sys
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pymupdf as fitz

from hw2tex.config import BookConfig, load_config
from hw2tex.extract import NoTextLayerError, crop_region, read_pdf
from hw2tex.index import document_text, index_textbook
from hw2tex.sheet import render_sheet
from hw2tex.models import Attachment, ResolvedProblem, TextbookIndex
from hw2tex.refs import parse_refs
from hw2tex.resolve import resolve_refs


def main(argv: list[str] | None = None) -> int:
    """Open both PDFs and write ``main.tex``. Returns a process status."""
    parser = argparse.ArgumentParser(prog="hw2tex")
    parser.add_argument("homework", type=Path, help="Homework sheet PDF")
    parser.add_argument("textbook", type=Path, help="Textbook PDF")
    parser.add_argument("-o", "--out", type=Path, default=Path("out"))
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--page-offset", type=int, default=None)
    parser.add_argument("--images", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--zip", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    config = load_config(args.config) if args.config else BookConfig()
    if args.page_offset is not None:
        config = config.with_offset(args.page_offset)

    # read_pdf and crop_region each call fitz.open. Hold one document per path
    # until this command finishes so the textbook is not reopened for every crop.
    with _reuse_open_pdfs():
        try:
            homework = read_pdf(args.homework, page_offset=0)
            index = index_textbook(args.textbook, config)
        except NoTextLayerError as exc:
            print(str(exc), file=sys.stderr)
            return 2

        parsed = parse_refs(document_text(homework), config)
        resolved = resolve_refs(
            parsed.refs,
            index,
            local_bodies=parsed.local_bodies,
            contexts=parsed.contexts,
        )
        report = _report(parsed.unresolved, resolved)
        if args.dry_run:
            print(_dry_run(resolved, parsed.unresolved), end="")
            print(report, end="")
            return 0

        if args.images:
            _crop_all(index, resolved, args.out / "figures")
        tex = render_sheet(resolved, parsed=parsed, config=config)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "main.tex").write_text(tex, encoding="utf-8")
        if args.zip:
            _write_zip(args.out, args.out.parent / f"{args.out.name}.zip")
        print(report, end="")
        return 0


@contextmanager
def _reuse_open_pdfs() -> Iterator[None]:
    """Return the same PyMuPDF document for repeated opens of one path."""
    real_open = fitz.open
    held: dict[Path, fitz.Document] = {}
    closers: list[Callable[[], None]] = []

    def open_once(*args, **kwargs):
        if kwargs or len(args) != 1 or not isinstance(args[0], (str, Path)):
            return real_open(*args, **kwargs)
        key = Path(args[0]).expanduser().resolve()
        document = held.get(key)
        if document is not None:
            return document
        document = real_open(args[0])
        held[key] = document
        original_close = document.close

        def ignore_close(*_args, **_kwargs) -> None:
            return None

        document.close = ignore_close  # type: ignore[method-assign]
        closers.append(original_close)
        return document

    fitz.open = open_once  # type: ignore[assignment]
    try:
        yield
    finally:
        fitz.open = real_open  # type: ignore[assignment]
        for close in reversed(closers):
            close()


def _crop_all(index: TextbookIndex, resolved: list[ResolvedProblem], figures: Path) -> None:
    figures.mkdir(parents=True, exist_ok=True)
    for item in resolved:
        if item.match is not None:
            dest = figures / f"{_slug(item)}-region.png"
            if _safe_crop(index.path, item.match.page, item.match.bbox, dest):
                item.attachments.append(
                    Attachment(
                        kind="region",
                        text="",
                        page=item.match.page,
                        bbox=item.match.bbox,
                        image_path=f"figures/{dest.name}",
                    )
                )
        updated: list[Attachment] = []
        for attachment in item.attachments:
            if attachment.kind == "region" or attachment.bbox is None or attachment.page is None:
                updated.append(attachment)
                continue
            name = _attachment_name(attachment)
            dest = figures / name
            if _safe_crop(index.path, attachment.page, attachment.bbox, dest):
                updated.append(replace(attachment, image_path=f"figures/{dest.name}"))
            else:
                updated.append(attachment)
        item.attachments = updated


def _safe_crop(pdf: Path, page: int, bbox: tuple[float, float, float, float], dest: Path) -> bool:
    try:
        crop_region(pdf, page, bbox, dest)
    except (RuntimeError, ValueError, IndexError):
        return False
    return dest.is_file() and dest.stat().st_size > 0


def _slug(item: ResolvedProblem) -> str:
    ref = item.ref
    bits = [ref.role]
    if ref.chapter is not None:
        bits.append(str(ref.chapter))
    if ref.section is not None:
        bits.append(str(ref.section))
    if ref.number is not None:
        bits.append(str(ref.number))
    if ref.local_id:
        bits.append(ref.local_id.replace(" ", ""))
    if ref.variant:
        bits.append(ref.variant.lower())
    return "-".join(bits)


def _attachment_name(attachment: Attachment) -> str:
    if attachment.numbers:
        return f"{attachment.kind}-{'-'.join(attachment.numbers)}.png"
    if attachment.name:
        safe = "".join(ch.lower() if ch.isalnum() else "-" for ch in attachment.name).strip("-")
        return f"{attachment.kind}-{safe}.png"
    page = attachment.page or 0
    box = attachment.bbox or (0, 0, 0, 0)
    token = "-".join(str(int(value)) for value in box)
    return f"{attachment.kind}-p{page}-{token}.png"


def _dry_run(resolved: list[ResolvedProblem], unparsed: list[str]) -> str:
    lines: list[str] = []
    for item in resolved:
        ref = item.ref
        label = ref.raw
        if item.status == "resolved" and item.match is not None:
            obj = item.match
            lines.append(
                f"RESOLVED {label} -> {obj.role} {'.'.join(obj.numbers)} PDF page {obj.page}"
            )
        elif item.status == "local":
            lines.append(f"LOCAL {ref.local_id}")
        else:
            near = ", ".join(f"{obj.role} {'.'.join(obj.numbers)} p.{obj.page}" for obj in item.near) or "none"
            lines.append(f"UNRESOLVED {label} near: {near}")
    for raw in unparsed:
        lines.append(f"UNPARSED {raw}")
    return "\n".join(lines) + ("\n" if lines else "")


def _report(unparsed: list[str], resolved: list[ResolvedProblem]) -> str:
    found = sum(1 for item in resolved if item.status in {"resolved", "local"})
    unresolved = sum(1 for item in resolved if item.status == "unresolved") + len(unparsed)
    low = sum(1 for item in resolved if item.low_confidence)
    return f"Found: {found}\nUnresolved: {unresolved}\nLow-confidence: {low}\n"


def _write_zip(folder: Path, dest: Path) -> None:
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        files = sorted(path for path in folder.rglob("*") if path.is_file())
        for path in files:
            info = zipfile.ZipInfo(path.relative_to(folder).as_posix())
            info.date_time = (2026, 1, 1, 0, 0, 0)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())


if __name__ == "__main__":
    raise SystemExit(main())
