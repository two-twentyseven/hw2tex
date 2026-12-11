"""Build a textbook index from the PDF text layer.

``index_textbook`` opens the PDF with the reader in ``hw2tex.extract``,
keeps labeled questions, exercises, examples, theorems, lemmas, definitions,
corollaries, figures, tables, and case studies, and ignores section headings.

Objects are stored once. ``index.lookup[(role, numbers)]`` is that object
list keyed by role and the exact number tuple, so a query does not scan
the book. ``("9", "1", "1")`` and ``("9", "1", "10")`` are different keys.
A two-column page is read down the left column, then the right, so a table
printed under a question stays with that question.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace
from pathlib import Path

from hw2tex.config import BookConfig
from hw2tex.extract import NoTextLayerError, read_pdf
from hw2tex.models import BBox, Graphic, IndexedObject, Span, TextbookIndex, TextLine

__all__ = ["NoTextLayerError", "index_textbook"]

_LABEL = re.compile(
    r"^(Review\s+Exercise|Section\s+Exercise|Conceptual\s+Exercise|Try\s*It|"
    r"Example|Exercise|Question|Problem|Theorem|Lemma|Definition|Corollary|"
    r"Case\s+Study|Figure|Table)"
    r"\s+(\d+(?:\.\d+)*)\s*(?:\(([^)]+)\))?\s*(.*)$",
    re.I,
)
_MODE = re.compile(
    r"^(?:Review\s+Exercises|Section\s+Exercises|Conceptual\s+Exercises|"
    r"Exercises|Examples|Questions|Problems)\s*$",
    re.I,
)
_CHAPTER = re.compile(r"^Chapter\s+(\d+)\b", re.I)
# "5.2 Hall's Theorem" is a heading. "0.25  1.75" is a data row, not a section.
_SECTION = re.compile(r"^(\d+)\.(\d+)\s+[A-Za-z]")
# Larsen problem labels are "11.3.1." with a trailing period and no role word.
_BARE_TRIPLE = re.compile(r"^(\d+)\.(\d+)\.(\d+)\.(?!\d)\s*(.*)$")
_NAMED = re.compile(r"^([A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*){0,4}'s\s+Theorem)\.?$")
_CONTENT_ROLES = {
    "question",
    "exercise",
    "example",
    "tryit",
    "problem",
    "conceptual",
    "theorem",
    "lemma",
    "definition",
    "corollary",
    "figure",
    "table",
    "case",
}
_STATEMENT_ROLES = {"theorem", "lemma", "definition", "corollary"}
# The label is not part of the statement. "Theorem 2.1" stops before ".10" or ".1.1".
_STATEMENT_LABEL = re.compile(
    r"^(?:Theorem|Lemma|Definition|Corollary)"
    r"\s+\d+(?:\.\d+)*"
    r"(?:\s*\([^)]*\))?"
    r"\s*[.:]?\s*",
    re.I,
)
_NUMBER_CELL = re.compile(r"[-−–]?\d+(?:\.\d+)?")
# ISLR prints "Exercises / Conceptual / 1." rather than "Conceptual Exercise 1".
_LIST_MODE = re.compile(r"^(Conceptual|Applied)$", re.I)
_SECTION_ONLY = re.compile(r"^(\d+)\.(\d+)$")
_ITEM_LINE = re.compile(r"^(\d+)\.\s+(\S.*)$")
_RUNNING_HEADER = re.compile(r"^\d+\.\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,5}$")
_ROW_SLACK = 3.0


def index_textbook(
    path: str | Path,
    config: BookConfig | None = None,
    cache_dir: str | Path | None = None,
    use_cache: bool = True,
) -> TextbookIndex:
    """Index ``path``. A scanned PDF raises NoTextLayerError."""
    pdf_path = Path(path)
    book = config or BookConfig()
    cache_path = _cache_path(pdf_path, book, cache_dir) if use_cache else None
    if cache_path is not None and cache_path.is_file():
        loaded = _load_cache(cache_path, pdf_path, book)
        if loaded is not None:
            return loaded
    document = read_pdf(pdf_path, page_offset=book.page_offset)
    objects = _index_lines(document.pages, book.default_role)
    index = _with_lookup(
        TextbookIndex(
            path=pdf_path,
            page_offset=book.page_offset,
            objects=objects,
            page_count=len(document.pages),
        )
    )
    if cache_path is not None:
        _save_cache(cache_path, index)
    return index


def _index_lines(pages: tuple, default_role: str = "problem") -> list[IndexedObject]:
    lines: list[TextLine] = []
    gutters: dict[int, float | None] = {}
    for page in pages:
        ordered, gutter = _reading_order(page.lines, page.width)
        lines.extend(ordered)
        gutters[page.number] = gutter
    heights = {page.number: page.height for page in pages}
    graphics = {page.number: page.graphics for page in pages}
    kinds = [_classify(line.text, default_role) for line in lines]
    _mark_exercise_lists(lines, kinds)
    chapter: int | None = None
    objects: list[IndexedObject] = []
    index = 0
    while index < len(lines):
        kind, payload = kinds[index]
        if kind == "heading":
            chapter = payload if payload is not None else chapter
            index += 1
            continue
        if kind != "label":
            index += 1
            continue
        role, numbers, name, _rest = payload
        if role == "conceptual" and len(numbers) == 1 and chapter is not None:
            numbers = (str(chapter),) + numbers
        body = [lines[index]]
        cursor = index + 1
        while cursor < len(lines) and kinds[cursor][0] == "body":
            body.append(lines[cursor])
            cursor += 1
        end_line = lines[cursor] if cursor < len(lines) else None
        objects.append(
            _object(role, numbers, name, body, end_line, graphics, heights, gutters)
        )
        index = cursor
    return objects


def _mark_exercise_lists(lines: list[TextLine], kinds: list[tuple[str, object]]) -> None:
    """Numbered items under Conceptual or Applied become exercises.

    The list is sequential. A running header such as "2. Statistical Learning"
    is not the next item. A later chapter title ends the list.
    """
    chapter: int | None = None
    mode: str | None = None
    nxt: int | None = None
    for index, line in enumerate(lines):
        text = " ".join(line.text.split())
        kind, payload = kinds[index]
        if kind == "heading" and isinstance(payload, int):
            chapter = payload
            # "2.4 Exercises" is the exercises section, not the next chapter.
            if "exercise" not in text.lower():
                mode = None
                nxt = None
            continue
        if kind == "label":
            continue
        if text.lower() == "exercises":
            kinds[index] = ("heading", None)
            mode = None
            nxt = None
            continue
        if _LIST_MODE.match(text):
            kinds[index] = ("heading", None)
            mode = text.lower()
            if mode == "conceptual" or nxt is None:
                nxt = 1
            continue
        section = _SECTION_ONLY.match(text)
        if section and _exercises_soon(lines, index):
            chapter = int(section.group(1))
            continue
        if mode is None or nxt is None:
            continue
        header = _RUNNING_HEADER.match(text)
        if header:
            title_number = int(text.split(".", 1)[0])
            if chapter is not None and title_number != chapter:
                mode = None
                nxt = None
            continue
        item = _ITEM_LINE.match(text)
        if item is None or int(item.group(1)) != nxt:
            continue
        number = item.group(1)
        numbers = (str(chapter), number) if chapter is not None else (number,)
        if mode == "conceptual":
            kinds[index] = ("label", ("conceptual", numbers, None, item.group(2)))
        else:
            kinds[index] = ("label", ("exercise", numbers, "Applied", item.group(2)))
        nxt = int(number) + 1


def _exercises_soon(lines: list[TextLine], index: int) -> bool:
    """A bare section number just above an Exercises heading sets the chapter."""
    for step in range(1, 4):
        cursor = index + step
        if cursor >= len(lines):
            return False
        if " ".join(lines[cursor].text.split()).lower() == "exercises":
            return True
    return False


def _classify(text: str, default_role: str = "problem") -> tuple[str, object]:
    label = _LABEL.match(text)
    if label:
        role, base_name = _normalize_role(label.group(1))
        numbers = tuple(label.group(2).split("."))
        paren = label.group(3)
        name = paren.strip() if paren else base_name
        return ("label", (role, numbers, name, label.group(4) or ""))
    if _MODE.match(text):
        return ("heading", None)
    chapter = _CHAPTER.match(text)
    if chapter:
        return ("heading", int(chapter.group(1)))
    if _SECTION.match(text):
        # "5.2 Hall's Theorem" and "2.1 Basic Theorems" are headings, not entries.
        return ("heading", int(_SECTION.match(text).group(1)))  # type: ignore[union-attr]
    bare = _BARE_TRIPLE.match(text)
    if bare:
        role = default_role if default_role in _CONTENT_ROLES else "problem"
        numbers = (bare.group(1), bare.group(2), bare.group(3))
        return ("label", (role, numbers, None, bare.group(4) or ""))
    named = _NAMED.match(text)
    if named:
        return ("label", ("theorem", (), named.group(1), ""))
    return ("body", None)


def _normalize_role(label: str) -> tuple[str, str | None]:
    key = re.sub(r"\s+", " ", label.strip().lower())
    table: dict[str, tuple[str, str | None]] = {
        "example": ("example", None),
        "try it": ("tryit", None),
        "tryit": ("tryit", None),
        "exercise": ("exercise", None),
        "review exercise": ("exercise", "Review"),
        "section exercise": ("exercise", "Section"),
        "conceptual exercise": ("conceptual", None),
        "question": ("question", None),
        "problem": ("problem", None),
        "theorem": ("theorem", None),
        "lemma": ("lemma", None),
        "definition": ("definition", None),
        "corollary": ("corollary", None),
        "figure": ("figure", None),
        "table": ("table", None),
        "case study": ("case", None),
    }
    return table.get(key, ("problem", None))


def _object(
    role: str,
    numbers: tuple[str, ...],
    name: str | None,
    body: list[TextLine],
    end_line: TextLine | None,
    graphics: dict[int, tuple[Graphic, ...]],
    heights: dict[int, float],
    gutters: dict[int, float | None] | None = None,
) -> IndexedObject:
    text = _object_text(role, body)
    owned = _graphics_in_territory(body[0], end_line, body, graphics, heights, gutters or {})
    spans = _spans(body, owned)
    bbox = spans[0].bbox if spans else body[0].bbox
    return IndexedObject(
        role=role,
        numbers=numbers,
        name=name,
        page=body[0].page,
        printed_page=body[0].printed_page,
        text=text,
        bbox=bbox,
        spans=tuple(spans),
        graphics=tuple(owned),
    )


def _object_text(role: str, body: list[TextLine]) -> str:
    """Join prose with spaces. Keep a table's cells as rows, not only its caption.

    Cells that share a baseline become one row. A caption that is not a grid
    stays in the text. Missing cells are left missing. A theorem, lemma,
    definition, or corollary stores its statement, not a second copy of the label.
    """
    if role == "table" and len(body) > 1:
        return _table_text(body[1:])
    if role in _STATEMENT_ROLES:
        return _statement_text(body)
    return _text_keeping_grids(body)


def _statement_text(body: list[TextLine]) -> str:
    """Textbook sentence for a numbered result. The label line is not the statement."""
    if not body:
        return ""
    lines = list(body)
    first = lines[0].text.strip()
    rest = _STATEMENT_LABEL.sub("", first, count=1).strip()
    if rest != first:
        if rest:
            lines[0] = replace(lines[0], text=rest)
        else:
            lines = lines[1:]
    if not lines:
        return ""
    return _text_keeping_grids(lines)


def _table_text(lines: list[TextLine]) -> str:
    visual = _visual_rows(lines)
    if len(visual) == 1 and len(visual[0]) == 1:
        return visual[0][0].text
    return "\n".join(_format_row(row) for row in visual)


def _text_keeping_grids(lines: list[TextLine]) -> str:
    """Space-join prose. A run of numeric rows stays one line per row."""
    visual = _visual_rows(lines)
    parts: list[str] = []
    prose: list[str] = []

    def flush() -> None:
        if prose:
            parts.append(" ".join(prose))
            prose.clear()

    def line_text(row: list[TextLine]) -> str:
        return _format_row(row) if len(row) > 1 else row[0].text

    index = 0
    while index < len(visual):
        run = _grid_run(visual, index)
        if run:
            flush()
            parts.append("\n".join(_format_row(row) for row in run))
            index += len(run)
            continue
        records = _record_run(visual, index, line_text)
        if records:
            flush()
            parts.append("\n".join(records))
            index += len(records)
            continue
        piece = line_text(visual[index])
        if _RUNNING_HEADER.match(piece.strip()):
            index += 1
            continue
        prose.append(piece)
        index += 1
    flush()
    return "\n".join(parts)


def _grid_run(rows: list[list[TextLine]], start: int) -> list[list[TextLine]]:
    """Numeric rows, plus a header row of the same width sitting just above them."""
    if start >= len(rows) or not _is_grid_row(rows[start]):
        return []
    end = start
    while end < len(rows) and _is_grid_row(rows[end]):
        end += 1
    run = rows[start:end]
    if len(run) < 2 or not any(_row_has_number(row) for row in run):
        return []
    return run


def _is_grid_row(row: list[TextLine]) -> bool:
    return len(row) >= 2


def _row_has_number(row: list[TextLine]) -> bool:
    return any(_NUMBER_CELL.fullmatch(line.text.strip()) for line in row)


def _record_run(
    rows: list[list[TextLine]],
    start: int,
    line_text,
) -> list[str]:
    """Single-span numeric rows, plus a same-width header on the line above."""
    if start >= len(rows):
        return []
    text = line_text(rows[start])
    cursor = start
    header = ""
    if not _is_record_line(text):
        if start + 1 >= len(rows):
            return []
        nxt = line_text(rows[start + 1])
        if not _is_record_line(nxt) or not _is_header_line(text, nxt):
            return []
        header = text
        cursor = start + 1
    chunk: list[str] = []
    while cursor < len(rows):
        piece = line_text(rows[cursor])
        if not _is_record_line(piece):
            break
        chunk.append(piece)
        cursor += 1
    if len(chunk) < 2:
        return []
    if header:
        chunk.insert(0, header)
    return chunk


def _is_record_line(text: str) -> bool:
    raw = text.strip()
    if not raw or raw.endswith("."):
        return False
    lowered = raw.lower()
    if lowered.startswith(
        ("figure ", "table ", "theorem ", "exercise ", "question ", "example ", "problem ", "definition ")
    ):
        return False
    tokens = [tok for tok in raw.replace("|", " ").split() if tok]
    if len(tokens) < 2 or len(tokens) > 6:
        return False
    return any(_NUMBER_CELL.fullmatch(tok.strip(".,")) for tok in tokens)


def _is_header_line(text: str, sample: str) -> bool:
    header = [tok for tok in text.replace("|", " ").split() if tok]
    width = len([tok for tok in sample.replace("|", " ").split() if tok])
    if len(header) != width or width < 2:
        return False
    if text.rstrip().endswith("."):
        return False
    return not any(_NUMBER_CELL.fullmatch(tok.strip(".,")) for tok in header)


def _format_row(row: list[TextLine]) -> str:
    ordered = sorted(row, key=lambda line: line.bbox[0])
    if len(ordered) == 1:
        return ordered[0].text
    return " | ".join(line.text for line in ordered)


def _visual_rows(lines: list[TextLine], gutter: float | None = None) -> list[list[TextLine]]:
    """Cluster text-layer lines that share a baseline. Do not invent cells.

    Lines on opposite sides of a column gutter stay apart, even when their
    baselines nearly match.
    """
    ordered = sorted(lines, key=lambda line: ((line.bbox[1] + line.bbox[3]) / 2, line.bbox[0]))
    rows: list[list[TextLine]] = []
    for line in ordered:
        center = (line.bbox[1] + line.bbox[3]) / 2
        if rows:
            previous = rows[-1][0]
            previous_center = (previous.bbox[1] + previous.bbox[3]) / 2
            same_band = abs(center - previous_center) <= _ROW_SLACK and line.page == previous.page
            if gutter is not None and not _same_column(line.bbox, previous.bbox, gutter):
                same_band = False
            if same_band:
                rows[-1].append(line)
                continue
        rows.append([line])
    return rows


def _reading_order(lines: tuple[TextLine, ...] | list[TextLine], width: float) -> tuple[list[TextLine], float | None]:
    """Left column, then right column. A row that crosses the gutter stays put."""
    if not lines:
        return [], None
    pending = list(lines)
    gutter = _column_gutter([[line] for line in pending], width)
    rows = _visual_rows(pending, gutter)
    if gutter is None:
        return [line for row in rows for line in sorted(row, key=lambda item: item.bbox[0])], None
    ordered: list[TextLine] = []
    pending_left: list[list[TextLine]] = []
    pending_right: list[list[TextLine]] = []

    def flush() -> None:
        for row in pending_left:
            ordered.extend(sorted(row, key=lambda item: item.bbox[0]))
        for row in pending_right:
            ordered.extend(sorted(row, key=lambda item: item.bbox[0]))
        pending_left.clear()
        pending_right.clear()

    for row in rows:
        side = _row_side(row, gutter)
        if side == "full":
            flush()
            ordered.extend(sorted(row, key=lambda item: item.bbox[0]))
        elif side == "left":
            pending_left.append(row)
        else:
            pending_right.append(row)
    flush()
    return ordered, gutter


def _column_gutter(rows: list[list[TextLine]], width: float) -> float | None:
    """The gap between two text columns, or None on a single-column page."""
    if width <= 0:
        return None
    left_edges: list[float] = []
    right_edges: list[float] = []
    for row in rows:
        if len(row) != 1:
            continue
        x0, _y0, x1, _y1 = row[0].bbox
        span = x1 - x0
        if span < 70:
            continue
        if span > width * 0.62 and x0 < width * 0.22:
            continue
        if x0 < width * 0.2 and x1 < width * 0.56:
            left_edges.append(x1)
        elif x0 > width * 0.42:
            right_edges.append(x0)
    if len(left_edges) < 2 or len(right_edges) < 2:
        return None
    left_edge = _quantile(left_edges, 0.8)
    right_edge = _quantile(right_edges, 0.2)
    if right_edge < left_edge + 12:
        return None
    return (left_edge + right_edge) / 2


def _quantile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = int(round(fraction * (len(ordered) - 1)))
    return ordered[min(len(ordered) - 1, max(0, index))]


def _row_side(row: list[TextLine], gutter: float) -> str:
    centers = [(line.bbox[0] + line.bbox[2]) / 2 for line in row]
    crosses = any(line.bbox[0] < gutter - 8 and line.bbox[2] > gutter + 8 for line in row)
    if crosses or (min(centers) <= gutter and max(centers) > gutter):
        return "full"
    if max(centers) <= gutter:
        return "left"
    return "right"


def _spans(body: list[TextLine], graphics: list[Graphic]) -> list[Span]:
    by_page: dict[int, list[BBox]] = {}
    printed: dict[int, int] = {}
    for line in body:
        by_page.setdefault(line.page, []).append(line.bbox)
        printed[line.page] = line.printed_page
    for graphic in graphics:
        by_page.setdefault(graphic.page, []).append(graphic.bbox)
        printed.setdefault(graphic.page, graphic.page)
    spans: list[Span] = []
    for page in sorted(by_page):
        spans.append(Span(page, printed[page], _union(by_page[page])))
    return spans


def _graphics_in_territory(
    start: TextLine,
    end_line: TextLine | None,
    body: list[TextLine],
    graphics: dict[int, tuple[Graphic, ...]],
    heights: dict[int, float],
    gutters: dict[int, float | None] | None = None,
) -> list[Graphic]:
    last_page = max(line.page for line in body)
    end_page = end_line.page if end_line is not None else last_page
    end_page = max(end_page, last_page)
    owned: list[Graphic] = []
    columns = gutters or {}
    for page in range(start.page, end_page + 1):
        for graphic in graphics.get(page, ()):
            center_y = (graphic.bbox[1] + graphic.bbox[3]) / 2
            if _inside(page, center_y, start, end_line, last_page, heights, graphic, columns):
                owned.append(graphic)
    return owned


def _inside(
    page: int,
    center_y: float,
    start: TextLine,
    end_line: TextLine | None,
    last_page: int,
    heights: dict[int, float],
    graphic: Graphic | None = None,
    gutters: dict[int, float | None] | None = None,
) -> bool:
    del heights
    if page < start.page:
        return False
    limit_page = end_line.page if end_line is not None else last_page
    if page > limit_page:
        return False
    if page == start.page and center_y < start.bbox[1] - 2:
        return False
    gutter = (gutters or {}).get(page)
    if (
        graphic is not None
        and gutter is not None
        and not _same_column(graphic.bbox, start.bbox, gutter)
    ):
        return False
    end_limits_this_column = end_line is not None and page == end_line.page
    if end_limits_this_column and gutter is not None and not _same_column(end_line.bbox, start.bbox, gutter):
        end_limits_this_column = False
    if end_limits_this_column and center_y >= end_line.bbox[1] - 0.5:  # type: ignore[union-attr]
        return False
    return True


def _same_column(box: BBox, other: BBox, gutter: float) -> bool:
    box_center = (box[0] + box[2]) / 2
    other_center = (other[0] + other[2]) / 2
    return (box_center <= gutter) == (other_center <= gutter)


def _union(boxes: list[BBox]) -> BBox:
    return (
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


def _cache_path(pdf_path: Path, book: BookConfig, cache_dir: str | Path | None) -> Path:
    digest = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]
    key = f"{digest}-{book.page_offset}-{book.numbering}-{book.default_role}-{code}"
    directory = Path(cache_dir) if cache_dir is not None else Path(".cache") / "hw2tex"
    return directory / f"{key}.json"


def _save_cache(path: Path, index: TextbookIndex) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "path": str(index.path),
        "page_offset": index.page_offset,
        "page_count": index.page_count,
        "objects": [_dump_object(obj) for obj in index.objects],
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _load_cache(path: Path, pdf_path: Path, book: BookConfig) -> TextbookIndex | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("page_offset") != book.page_offset:
            return None
        objects = [_load_object(item) for item in payload["objects"]]
    except (OSError, KeyError, TypeError, json.JSONDecodeError):
        return None
    return _with_lookup(
        TextbookIndex(pdf_path, book.page_offset, objects, int(payload["page_count"]))
    )


def _dump_object(obj: IndexedObject) -> dict[str, object]:
    return {
        "role": obj.role,
        "numbers": list(obj.numbers),
        "name": obj.name,
        "page": obj.page,
        "printed_page": obj.printed_page,
        "text": obj.text,
        "bbox": list(obj.bbox),
        "spans": [
            {
                "page": span.page,
                "printed_page": span.printed_page,
                "bbox": list(span.bbox),
            }
            for span in obj.spans
        ],
        "graphics": [
            {"kind": graphic.kind, "page": graphic.page, "bbox": list(graphic.bbox)}
            for graphic in obj.graphics
        ],
    }


def _load_object(raw: dict[str, object]) -> IndexedObject:
    spans = tuple(
        Span(int(item["page"]), int(item["printed_page"]), _tuple4(item["bbox"]))
        for item in raw["spans"]  # type: ignore[union-attr]
    )
    graphics = tuple(
        Graphic(str(item["kind"]), int(item["page"]), _tuple4(item["bbox"]))
        for item in raw["graphics"]  # type: ignore[union-attr]
    )
    numbers = tuple(str(part) for part in raw["numbers"])  # type: ignore[union-attr]
    return IndexedObject(
        role=str(raw["role"]),
        numbers=numbers,
        name=raw["name"] if raw["name"] is None else str(raw["name"]),
        page=int(raw["page"]),  # type: ignore[arg-type]
        printed_page=int(raw["printed_page"]),  # type: ignore[arg-type]
        text=str(raw["text"]),
        bbox=_tuple4(raw["bbox"]),
        spans=spans,
        graphics=graphics,
    )


def _tuple4(raw: object) -> BBox:
    values = list(raw)  # type: ignore[arg-type]
    return (float(values[0]), float(values[1]), float(values[2]), float(values[3]))


def _label_key(role: str, numbers: tuple[str, ...]) -> tuple[str, tuple[str, ...]]:
    """Exact label key. Number parts stay strings, so 2.1 is not 2.10."""
    return (role, tuple(numbers))


def _build_lookup(
    objects: list[IndexedObject],
) -> dict[tuple[str, tuple[str, ...]], tuple[IndexedObject, ...]]:
    grouped: dict[tuple[str, tuple[str, ...]], list[IndexedObject]] = {}
    for obj in objects:
        if obj.role not in _CONTENT_ROLES:
            continue
        grouped.setdefault(_label_key(obj.role, obj.numbers), []).append(obj)
    return {key: tuple(group) for key, group in grouped.items()}


def _with_lookup(index: TextbookIndex) -> TextbookIndex:
    """Attach the role/number dict and point ``with_role`` at it."""
    lookup = _build_lookup(index.objects)
    named = [
        obj
        for obj in index.objects
        if obj.name and obj.role in {"theorem", "lemma", "definition", "corollary"}
    ]
    named.sort(key=lambda obj: len(obj.name or ""), reverse=True)
    index.lookup = lookup  # type: ignore[attr-defined]
    index.named = tuple(named)  # type: ignore[attr-defined]

    def with_role(role: str, numbers: tuple[str, ...]) -> list[IndexedObject]:
        return list(lookup.get(_label_key(role, numbers), ()))

    index.with_role = with_role  # type: ignore[method-assign]
    return index
