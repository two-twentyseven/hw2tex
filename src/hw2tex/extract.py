"""PDF reader.

One pipeline: open the PDF with PyMuPDF, emit text lines with 1-based PDF
page numbers and bounding boxes, then set the printed page to
``pdf page - offset``. Cropping a region to a PNG is a separate call.
A file with no text layer raises NoTextLayerError. This module does not OCR.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

from hw2tex.models import BBox, Graphic, PdfDocument, PdfPage, TextLine

_GAP = 4.0
_SPACE_GAP = 0.25


class NoTextLayerError(RuntimeError):
    """The PDF has no extractable text layer, so it looks scanned."""


def printed_page_number(pdf_page: int, page_offset: int) -> int:
    """Printed page = 1-based PDF page minus ``page_offset``.

    Larsen: printed = PDF page - 11. Verstraete: offset 0, so the two agree.
    """
    if pdf_page < 1:
        raise ValueError(f"PDF pages are 1-based, got {pdf_page}")
    return pdf_page - page_offset


def read_pdf(path: str | Path, page_offset: int = 0) -> PdfDocument:
    """Read the text layer of ``path``.

    Each line keeps the 1-based PDF page, its bounding box, and the printed
    page (PDF page minus ``page_offset``). Graphic boxes are recorded beside
    the lines so a later step can attach a figure. Cropping is ``crop_region``.
    A file whose pages contain no text raises NoTextLayerError.
    """
    pdf_path = Path(path)
    document = fitz.open(pdf_path)
    try:
        pages = tuple(
            _read_page(page, pdf_page, page_offset)
            for pdf_page, page in enumerate(document, start=1)
        )
    finally:
        document.close()
    if not any(page.lines for page in pages):
        raise NoTextLayerError(
            f"{pdf_path} has no text layer (scanned PDF). "
            "Refusing to continue without a text layer."
        )
    return PdfDocument(path=pdf_path, page_offset=page_offset, pages=pages)


def crop_region(
    pdf: str | Path,
    page: int,
    bbox: BBox,
    dest: str | Path,
    padding: float = 3.0,
) -> Path:
    """Crop ``bbox`` on a 1-based PDF page and write a PNG.

    This does not read the text layer and does not OCR.
    """
    if page < 1:
        raise ValueError(f"PDF pages are 1-based, got {page}")
    dest_path = Path(dest)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    document = fitz.open(pdf)
    try:
        pdf_page = document[page - 1]
        rect = fitz.Rect(*bbox)
        rect.x0 -= padding
        rect.y0 -= padding
        rect.x1 += padding
        rect.y1 += padding
        rect &= pdf_page.rect
        if rect.is_empty or rect.width < 1 or rect.height < 1:
            raise ValueError(f"empty crop on page {page}: {bbox}")
        pixmap = pdf_page.get_pixmap(matrix=fitz.Matrix(2, 2), clip=rect, alpha=False)
        pixmap.save(str(dest_path))
    finally:
        document.close()
    return dest_path


def _read_page(page: fitz.Page, pdf_page: int, page_offset: int) -> PdfPage:
    """Emit this page's lines, then stamp the printed page number."""
    data = page.get_text("dict")
    printed = printed_page_number(pdf_page, page_offset)
    lines = tuple(
        TextLine(page=pdf_page, printed_page=printed, bbox=bbox, text=text)
        for bbox, text in _text_lines(data)
    )
    graphics = tuple(_graphics(page, data, pdf_page))
    return PdfPage(
        number=pdf_page,
        printed_page=printed,
        width=float(page.rect.width),
        height=float(page.rect.height),
        lines=lines,
        graphics=graphics,
    )


def _text_lines(data: dict) -> list[tuple[BBox, str]]:
    """Text-layer lines as ``(bbox, text)``. The PDF page is applied by the caller."""
    lines: list[tuple[BBox, str]] = []
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for raw_box, text in _split_spans(line.get("spans", [])):
                if text:
                    lines.append((raw_box, text))
    lines.sort(key=lambda item: (item[0][1], item[0][0]))
    return lines


def _split_spans(spans: list) -> list[tuple[BBox, str]]:
    """One visual line can hold two columns. A wide gap starts a new line."""
    ordered = sorted(
        (span for span in spans if span.get("text")),
        key=lambda span: (
            float(span.get("bbox", (0.0, 0.0))[0]),
            float(span.get("bbox", (0.0, 0.0, 0.0, 0.0))[1]),
        ),
    )
    if not ordered:
        return []
    groups: list[list] = [[ordered[0]]]
    previous_x1 = float(ordered[0].get("bbox", (0.0, 0.0, 0.0, 0.0))[2])
    for span in ordered[1:]:
        raw_box = span.get("bbox")
        gap = float(raw_box[0]) - previous_x1 if raw_box is not None else 0.0
        if gap > 24:
            groups.append([span])
        else:
            groups[-1].append(span)
        if raw_box is not None:
            previous_x1 = float(raw_box[2])
    pieces: list[tuple[BBox, str]] = []
    for group in groups:
        boxes = [_box(span["bbox"]) for span in group if span.get("bbox")]
        if not boxes:
            continue
        bbox = (
            min(box[0] for box in boxes),
            min(box[1] for box in boxes),
            max(box[2] for box in boxes),
            max(box[3] for box in boxes),
        )
        pieces.append((bbox, _join_spans(group)))
    return pieces


def _join_spans(spans: list) -> str:
    """Join spans on one visual line, inserting a space where the PDF left a gap."""
    ordered = sorted(
        (span for span in spans if span.get("text")),
        key=lambda span: (
            float(span.get("bbox", (0.0, 0.0))[0]),
            float(span.get("bbox", (0.0, 0.0, 0.0, 0.0))[1]),
        ),
    )
    parts: list[str] = []
    previous_x1: float | None = None
    for span in ordered:
        piece = str(span["text"])
        raw_box = span.get("bbox")
        if previous_x1 is not None and raw_box is not None and parts:
            gap = float(raw_box[0]) - previous_x1
            size = float(span.get("size") or 11.0)
            needs_space = gap > max(1.5, _SPACE_GAP * size)
            if needs_space and not parts[-1].endswith(" ") and not piece.startswith(" "):
                parts.append(" ")
        parts.append(piece)
        if raw_box is not None:
            previous_x1 = float(raw_box[2])
    return " ".join("".join(parts).split())


def _graphics(page: fitz.Page, data: dict, pdf_page: int) -> list[Graphic]:
    graphics: list[Graphic] = []
    for bbox in _image_boxes(data):
        graphics.append(Graphic("image", pdf_page, bbox))
    for kind, bbox in _drawing_boxes(page):
        graphics.append(Graphic(kind, pdf_page, bbox))
    graphics.sort(key=lambda item: (item.bbox[1], item.bbox[0], item.kind))
    return graphics


def _image_boxes(data: dict) -> list[BBox]:
    """Image boxes already present on the page's single ``get_text('dict')`` pass.

    ``Page.get_image_info`` builds a second text page, so it is not called.
    """
    boxes = [
        _box(block["bbox"])
        for block in data.get("blocks", [])
        if block.get("type") == 1 and block.get("bbox")
    ]
    return _unique_boxes(boxes)


def _drawing_boxes(page: fitz.Page) -> list[tuple[str, BBox]]:
    rects: list[fitz.Rect] = []
    page_area = page.rect
    for drawing in page.get_drawings():
        raw = drawing.get("rect")
        if raw is None:
            continue
        rect = fitz.Rect(raw)
        if rect.width < 2 or rect.height < 2:
            continue
        if rect.width > page_area.width * 0.92 and rect.height > page_area.height * 0.92:
            continue
        rects.append(rect)
    grouped: list[tuple[str, BBox]] = []
    for cluster in _clusters(rects):
        union = cluster[0]
        for rect in cluster[1:]:
            union |= rect
        kind = "table" if len(cluster) >= 4 else "drawing"
        box = _box(union)
        # A rule or a code underline is not a figure.
        if box[3] - box[1] < 14 or box[2] - box[0] < 14:
            continue
        grouped.append((kind, box))
    return grouped


def _clusters(rects: list[fitz.Rect]) -> list[list[fitz.Rect]]:
    """Group rectangles that touch or sit a few points apart."""
    pending = list(rects)
    clusters: list[list[fitz.Rect]] = []
    while pending:
        seed = pending.pop(0)
        group = [seed]
        union = fitz.Rect(seed)
        grew = True
        while grew:
            grew = False
            rest: list[fitz.Rect] = []
            padded = fitz.Rect(union)
            padded.x0 -= _GAP
            padded.y0 -= _GAP
            padded.x1 += _GAP
            padded.y1 += _GAP
            for rect in pending:
                if padded.intersects(rect) or _near(union, rect):
                    group.append(rect)
                    union |= rect
                    grew = True
                else:
                    rest.append(rect)
            pending = rest
        clusters.append(group)
    return clusters


def _near(left: fitz.Rect, right: fitz.Rect) -> bool:
    dx = max(0.0, max(left.x0, right.x0) - min(left.x1, right.x1))
    dy = max(0.0, max(left.y0, right.y0) - min(left.y1, right.y1))
    return dx <= _GAP and dy <= _GAP


def _box(raw: object) -> BBox:
    x0, y0, x1, y1 = raw  # type: ignore[misc]
    return (float(x0), float(y0), float(x1), float(y1))


def _unique_boxes(boxes: list[BBox]) -> list[BBox]:
    seen: list[BBox] = []
    for box in boxes:
        if not any(_same(box, other) for other in seen):
            seen.append(box)
    return seen


def _same(left: BBox, right: BBox) -> bool:
    return all(abs(a - b) < 0.5 for a, b in zip(left, right, strict=True))
