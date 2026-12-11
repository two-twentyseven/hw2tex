"""Build a textbook index from the PDF text layer.

``index_textbook`` opens the PDF with the reader in ``hw2tex.extract``,
keeps labeled questions, exercises, examples, theorems, lemmas, definitions,
corollaries, figures, and tables, and ignores section headings.

Objects are stored once. ``index.lookup[(role, numbers)]`` is that object
list keyed by role and the exact number tuple, so a query does not scan
the book. ``("9", "1", "1")`` and ``("9", "1", "10")`` are different keys.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from hw2tex.config import BookConfig
from hw2tex.extract import NoTextLayerError, read_pdf
from hw2tex.models import BBox, Graphic, IndexedObject, Span, TextbookIndex, TextLine

__all__ = ["NoTextLayerError", "index_textbook"]

_LABEL = re.compile(
    r"^(Review\s+Exercise|Section\s+Exercise|Conceptual\s+Exercise|Try\s*It|"
    r"Example|Exercise|Question|Problem|Theorem|Lemma|Definition|Corollary|Figure|Table)"
    r"\s+(\d+(?:\.\d+)*)\s*(?:\(([^)]+)\))?\s*(.*)$",
    re.I,
)
_MODE = re.compile(
    r"^(?:Review\s+Exercises|Section\s+Exercises|Conceptual\s+Exercises|"
    r"Exercises|Examples|Questions|Problems)\s*$",
    re.I,
)
_CHAPTER = re.compile(r"^Chapter\s+(\d+)\b", re.I)
_SECTION = re.compile(r"^(\d+)\.(\d+)\s+\S")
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
}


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
    lines: list[TextLine] = [line for page in pages for line in page.lines]
    heights = {page.number: page.height for page in pages}
    graphics = {page.number: page.graphics for page in pages}
    kinds = [_classify(line.text, default_role) for line in lines]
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
            _object(role, numbers, name, body, end_line, graphics, heights)
        )
        index = cursor
    return objects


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
) -> IndexedObject:
    text = " ".join(line.text for line in body)
    owned = _graphics_in_territory(body[0], end_line, body, graphics, heights)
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
) -> list[Graphic]:
    last_page = max(line.page for line in body)
    end_page = end_line.page if end_line is not None else last_page
    end_page = max(end_page, last_page)
    owned: list[Graphic] = []
    for page in range(start.page, end_page + 1):
        for graphic in graphics.get(page, ()):
            center_y = (graphic.bbox[1] + graphic.bbox[3]) / 2
            if _inside(page, center_y, start, end_line, last_page, heights):
                owned.append(graphic)
    return owned


def _inside(
    page: int,
    center_y: float,
    start: TextLine,
    end_line: TextLine | None,
    last_page: int,
    heights: dict[int, float],
) -> bool:
    del heights
    if page < start.page:
        return False
    limit_page = end_line.page if end_line is not None else last_page
    if page > limit_page:
        return False
    if page == start.page and center_y < start.bbox[1] - 2:
        return False
    if end_line is not None and page == end_line.page and center_y >= end_line.bbox[1] - 0.5:
        return False
    return True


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
    index.lookup = lookup  # type: ignore[attr-defined]

    def with_role(role: str, numbers: tuple[str, ...]) -> list[IndexedObject]:
        return list(lookup.get(_label_key(role, numbers), ()))

    index.with_role = with_role  # type: ignore[method-assign]
    return index
