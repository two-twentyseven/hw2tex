"""PDF reader.

Opens a PDF with PyMuPDF, reads the text layer (page numbers and bounding
boxes), applies a printed-page offset, and crops figure or table regions.
Scanned pages with no text layer raise NoTextLayerError. This module does
not OCR.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

from hw2tex.models import BBox, Graphic, PdfDocument, PdfPage, TextLine

_GAP = 4.0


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
    """Read the text layer and graphic boxes from ``path``.

    Pages are 1-based. Each line keeps its bounding box and printed page.
    A file whose pages contain no text raises NoTextLayerError.
    """
    pdf_path = Path(path)
    document = fitz.open(pdf_path)
    try:
        pages: list[PdfPage] = []
        found_text = False
        for index, page in enumerate(document):
            pdf_page = index + 1
            printed = printed_page_number(pdf_page, page_offset)
            lines = _lines(page, pdf_page, printed)
            if any(line.text for line in lines):
                found_text = True
            graphics = _graphics(page, pdf_page)
            pages.append(
                PdfPage(
                    number=pdf_page,
                    printed_page=printed,
                    width=float(page.rect.width),
                    height=float(page.rect.height),
                    lines=tuple(lines),
                    graphics=tuple(graphics),
                )
            )
    finally:
        document.close()

    if not found_text:
        raise NoTextLayerError(
            f"{pdf_path} has no text layer (scanned PDF). "
            "Refusing to continue without a text layer."
        )
    return PdfDocument(path=pdf_path, page_offset=page_offset, pages=tuple(pages))


def crop_region(
    pdf: str | Path,
    page: int,
    bbox: BBox,
    dest: str | Path,
    padding: float = 3.0,
) -> Path:
    """Crop ``bbox`` on a 1-based PDF page and write a PNG."""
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


def _lines(page: fitz.Page, pdf_page: int, printed: int) -> list[TextLine]:
    lines: list[TextLine] = []
    data = page.get_text("dict")
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            text = "".join(span.get("text", "") for span in line.get("spans", []))
            text = " ".join(text.split())
            if not text:
                continue
            raw_box = line.get("bbox", block.get("bbox"))
            bbox = _box(raw_box)
            lines.append(TextLine(pdf_page, printed, bbox, text))
    lines.sort(key=lambda item: (item.bbox[1], item.bbox[0]))
    return lines


def _graphics(page: fitz.Page, pdf_page: int) -> list[Graphic]:
    graphics: list[Graphic] = []
    for bbox in _image_boxes(page):
        graphics.append(Graphic("image", pdf_page, bbox))
    for kind, bbox in _drawing_boxes(page):
        graphics.append(Graphic(kind, pdf_page, bbox))
    graphics.sort(key=lambda item: (item.bbox[1], item.bbox[0], item.kind))
    return graphics


def _image_boxes(page: fitz.Page) -> list[BBox]:
    boxes: list[BBox] = []
    info_fn = getattr(page, "get_image_info", None)
    if info_fn is not None:
        for info in info_fn():
            bbox = info.get("bbox")
            if bbox:
                boxes.append(_box(bbox))
    data = page.get_text("dict")
    for block in data.get("blocks", []):
        if block.get("type") == 1 and block.get("bbox"):
            boxes.append(_box(block["bbox"]))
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
        grouped.append((kind, _box(union)))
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
