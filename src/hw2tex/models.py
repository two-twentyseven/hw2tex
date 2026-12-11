"""Dataclasses shared by the reader, parser, index, and renderer."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

BBox = tuple[float, float, float, float]


@dataclass(frozen=True)
class ProblemRef:
    """One citation taken from a homework sheet.

    ``page`` is a printed page, a ``(start, end)`` printed range, or None.
    ``number`` is the leaf problem number. A trailing star on the sheet is a
    hint mark and is not part of ``number``.
    """

    chapter: int | None
    section: int | None
    number: int | None
    role: str
    parts: tuple[str, ...]
    page: int | tuple[int, int] | None
    raw: str
    local_id: str | None
    variant: str | None = None


@dataclass(frozen=True)
class ParseResult:
    """Citations found in homework text, plus anything that could not be parsed."""

    refs: list[ProblemRef]
    unresolved: list[str]
    local_bodies: dict[str, str] = field(default_factory=dict)
    course: str | None = None
    title: str | None = None
    due: str | None = None
    notes: tuple[str, ...] = ()
    # Prose the sheet printed under a citation, keyed by id(ref). Used to
    # tell chapter-less "Conceptual Exercise 7" items apart. Not a solution.
    contexts: dict[int, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Graphic:
    """A drawing, embedded image, or ruled table on one PDF page."""

    kind: str
    page: int
    bbox: BBox


@dataclass(frozen=True)
class TextLine:
    """One visual line from the PDF text layer."""

    page: int
    printed_page: int
    bbox: BBox
    text: str


@dataclass(frozen=True)
class Span:
    """Region of one indexed object on a single PDF page."""

    page: int
    printed_page: int
    bbox: BBox


@dataclass(frozen=True)
class IndexedObject:
    """A labeled textbook object found by the PDF reader."""

    role: str
    numbers: tuple[str, ...]
    name: str | None
    page: int
    printed_page: int
    text: str
    bbox: BBox
    spans: tuple[Span, ...] = ()
    graphics: tuple[Graphic, ...] = ()

    @property
    def printed_pages(self) -> tuple[int, ...]:
        pages = [self.printed_page]
        pages.extend(span.printed_page for span in self.spans)
        return tuple(dict.fromkeys(pages))


@dataclass(frozen=True)
class PdfPage:
    """Text and graphics from one PDF page."""

    number: int
    printed_page: int
    width: float
    height: float
    lines: tuple[TextLine, ...]
    graphics: tuple[Graphic, ...]

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


@dataclass(frozen=True)
class PdfDocument:
    """Text layer of a PDF, with 1-based page numbers and bounding boxes."""

    path: Path
    page_offset: int
    pages: tuple[PdfPage, ...]

    @property
    def text(self) -> str:
        return "\n".join(page.text for page in self.pages if page.text)


@dataclass
class TextbookIndex:
    """Labeled objects read from one textbook PDF."""

    path: Path
    page_offset: int
    objects: list[IndexedObject]
    page_count: int

    def with_role(self, role: str, numbers: tuple[str, ...]) -> list[IndexedObject]:
        return [obj for obj in self.objects if obj.role == role and obj.numbers == numbers]


@dataclass(frozen=True)
class Attachment:
    """Theorem, figure, table, or in-region graphic kept with a resolved problem."""

    kind: str
    text: str
    page: int | None = None
    bbox: BBox | None = None
    numbers: tuple[str, ...] = ()
    name: str | None = None
    image_path: str | None = None
    missing: bool = False


@dataclass
class ResolvedProblem:
    """A homework reference after it has been matched against the textbook index."""

    ref: ProblemRef
    status: str
    match: IndexedObject | None
    attachments: list[Attachment]
    near: list[IndexedObject]
    local_body: str = ""
    low_confidence: bool = False
