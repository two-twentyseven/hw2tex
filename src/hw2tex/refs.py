"""Parse homework text into ProblemRef objects.

Citations that do not match a known shape go to ``unresolved``. A line that
only names relevant textbook sections produces no refs and is not unresolved.
"""

from __future__ import annotations

import re
from dataclasses import replace

from hw2tex.config import BookConfig
from hw2tex.models import ParseResult, ProblemRef

_RELEVANT = re.compile(r"^\s*relevant\s+sections?\b", re.I)
_SHEET_NOTE = re.compile(r"^(?:lecture\s+notes?|notes|hints?|clarifications?)\b", re.I)
_TRAILER_LINE = re.compile(r"^and\s+problems?\b", re.I)
_H_RANGE = re.compile(r"\bProblems?\s+H-(\d+)\s+through\s+H-(\d+)\b", re.I)
_H_ONE = re.compile(r"\bProblem\s+(H-\d+)\b\s*[:.]?\s*(.*)$", re.I)
_LOCAL_PROBLEM = re.compile(r"^Problem\s+(\d+)\s*[:.]\s*(.*)$", re.I)
_CHAPTER_HASH = re.compile(r"\bChapter\s+(\d+)\s*#\s*(.+)$", re.I)
_HASH_ITEM = re.compile(r"(\d+)\.(\d+)\s*\*?\s*(?:\(([^)]*)\))?")
_SECTION_LIST = re.compile(r"\bSection\s+(\d+)\.(\d+)\s*:\s*(.+)$", re.I)
_CHAPTER_PROBLEMS = re.compile(r"\bChapter\s+(\d+)\s*,\s*problems?\s+(.+)$", re.I)
_ODD_EVEN = re.compile(
    r"\b(odd|even)\s+problems\s+in\s+(\d+)\.(\d+)\s*,\s*(\d+)\s*-\s*(\d+)\b",
    re.I,
)
_PAGES = re.compile(r"\bpp?\.\s*(\d+)\s*(?:-\s*(\d+))?\s*,\s*(.+)$", re.I)
_CH_SINGLE = re.compile(r"\bCh\.\s*(\d+)\s+#\s*(\d+)\b", re.I)
_CONCEPTUAL_CH = re.compile(
    r"\(?\s*Ch\.?\s*(\d+)\s+conceptual\s+exercise\s+(\d+)\s*\)?",
    re.I,
)
_CONCEPTUAL = re.compile(r"\bConceptual\s+exercise\s+(\d+)\b", re.I)
_APPLIED = re.compile(r"\bApplied\s+exercise\s+(\d+)\b", re.I)
_PAGE_RANGE_Q = re.compile(
    r"\bpages?\s+(\d+)\s*[-–—]\s*(\d+)\s*,?\s*(?:for\s+(?:one\s+)?)?question(?:\s+(\d+)\.(\d+)\.(\d+))?",
    re.I,
)
_PAGE_Q = re.compile(
    r"\bpage\s+(\d+)\s*,?\s*question\s+(\d+)\.(\d+)\.(\d+)",
    re.I,
)
_LABELED = re.compile(
    r"\b(Review\s+Exercise|Section\s+Exercise|Conceptual\s+Exercise|Try\s*It|"
    r"Example|Question|Problem|Exercise)"
    r"\s+(\d+)\.(\d+)(?:\.(\d+))?\s*\*?\s*(?:\(([^)]*)\))?",
    re.I,
)
_BARE = re.compile(r"(?<![\w.])(\d+)\.(\d+)\.(\d+)\s*\*?(?![\d.])")
_PARTS_CLAUSE = re.compile(
    r"\bDo\s+(\([a-z]\)(?:\s*(?:,|and)\s*\([a-z]\))*)\s+only\b\.?",
    re.I,
)
_INCOMPLETE = re.compile(
    r"(?:Exercise|Question|Problem|Example|Try\s*It)\s+\d+\.\d+\.",
    re.I,
)
_ATTEMPT = re.compile(
    r"\b(question|exercise|example|problem|section|chapter|page|try\s*it|conceptual)\b|[?]{2,}|\d+\.\d+",
    re.I,
)
_TOPLEVEL = re.compile(
    r"^(?:relevant\s+sections\b|"
    r"problems?\s+H-\d|"
    r"problem\s+(?:H-\d+|\d+\s*[:.])|"
    r"chapter\s+\d+\s*#|"
    r"chapter\s+\d+\s*,\s*problems?\b|"
    r"section\s+\d+\.\d+\s*:|"
    r"(?:odd|even)\s+problems\b|"
    r"pp?\.\s*\d|"
    r"ch\.\s*\d+\s+#|"
    r"\(?\s*ch\.?\s*\d+\s+conceptual\b|"
    r"conceptual\s+exercise\b|"
    r"(?:review\s+exercise|section\s+exercise|try\s*it|example|question|problem|exercise)\s+\d|"
    r"\d+\.\d+\.\d+\*?)$",
    re.I,
)
_COURSE = re.compile(r"^(?:course\s*:\s*)?(.+)$", re.I)
_COURSE_CODE = re.compile(
    r"^(?:course\s*:\s*)?((?:math|stat|stats|cse|ece|physics|chemistry)\s+\d+\w*)$",
    re.I,
)
_DUE = re.compile(r"^due\b\s*:?\s*(.+)$", re.I)
_TITLE = re.compile(r"^(?:title\s*:\s*)?(homework\b.*)$", re.I)
_COURSE_LINE = re.compile(
    r"^((?:math|stat|stats|cse|ece|physics|chemistry)\s+\d+\w*(?:\s*,.+)?)$",
    re.I,
)
_TITLE_COURSE = re.compile(
    r"^(homework\s+#?\s*\d+)\s*,\s*((?:math|stat|stats)\s+.+)$",
    re.I,
)
_TITLE_DUE = re.compile(r",?\s*\bdue\b\s*:?\s*(.+)$", re.I)
_COURSE_HW = re.compile(
    r"^((?:math|stat|stats|cse|ece)\s+\d+\w*)\s*:\s*(homework\b.*)$",
    re.I,
)
_TURN_IN = re.compile(r"^turn in\b.*\bby\s+(.+)$", re.I)
_PROSE_SKIP = re.compile(r"^(?:write up|name\s*:|id\s*:|student\s*:)", re.I)


def parse_refs(text: str, config: BookConfig | None = None) -> ParseResult:
    """Parse ``text`` into refs and an unresolved list. Nothing cited is dropped."""
    del config  # Numbering lives on the book config; shapes here are explicit.
    refs: list[ProblemRef] = []
    unresolved: list[str] = []
    local_bodies: dict[str, str] = {}
    course: str | None = None
    title: str | None = None
    due: str | None = None
    notes: list[str] = []
    contexts: dict[int, str] = {}
    chapter_ctx: int | None = None
    active_local: str | None = None
    active_note = False
    active_context: ProblemRef | None = None

    for raw_line in text.splitlines():
        line = " ".join(raw_line.split())
        if not line:
            continue
        headed = _COURSE_HW.match(line)
        if headed:
            if not course:
                course = headed.group(1).strip()
            title, course, due = _take_title(headed.group(2).strip(), title, course, due)
            active_local = None
            active_note = False
            active_context = None
            continue
        meta = _metadata(line)
        if meta is not None:
            kind, value = meta
            if kind == "course" and value:
                course = value
            elif kind == "title" and value:
                title, course, due = _take_title(value, title, course, due)
            elif kind == "due" and value:
                due = value
            active_local = None
            active_note = False
            active_context = None
            continue
        if _TRAILER_LINE.match(line):
            notes.append(line)
            active_local = None
            active_note = False
            active_context = None
            continue
        starred = re.sub(r"^[∗*]+\s*", "", line)
        if _RELEVANT.match(line) or _SHEET_NOTE.match(line) or _SHEET_NOTE.match(starred):
            notes.append(line)
            active_note = True
            active_local = None
            active_context = None
            continue
        if active_note and not _is_toplevel(line):
            peek, _, peek_local, _peek_inline = _scan(line, chapter_ctx)
            if not peek and peek_local is None:
                notes[-1] = f"{notes[-1]}\n{line}"
                continue
        active_note = False
        if _PARTS_CLAUSE.fullmatch(line):
            _apply_parts(refs, _letters(_PARTS_CLAUSE.fullmatch(line).group(1)))  # type: ignore[union-attr]
            continue
        if _INCOMPLETE.fullmatch(line):
            unresolved.append(line)
            active_local = None
            continue
        if active_local and not _is_toplevel(line):
            _append_body(local_bodies, active_local, line)
            nested, chapter_ctx, _nested_local, _nested_inline = _scan(line, chapter_ctx)
            if nested:
                refs.extend([ref for ref in nested if ref.role != "local" or ref.local_id != active_local])
            continue

        if _CHAPTER_HASH.search(line):
            notes.append(line)
        stripped, extra_parts = _strip_parts(line)
        found, chapter_ctx, local_id, inline = _scan(stripped, chapter_ctx)
        if inline:
            extra, chapter_ctx, _extra_local, _extra_inline = _scan(inline, chapter_ctx)
            found.extend(ref for ref in extra if ref.role != "local")
        if extra_parts and found:
            found[-1] = replace(found[-1], parts=found[-1].parts or extra_parts)
        if local_id:
            if not any(ref.local_id == local_id and ref.role == "local" for ref in refs):
                refs.extend(ref for ref in found if ref.local_id == local_id)
            refs.extend(ref for ref in found if ref.local_id != local_id)
            active_local = local_id
            if inline:
                _append_body(local_bodies, local_id, inline)
            elif local_id not in local_bodies:
                local_bodies[local_id] = ""
            continue
        if found:
            refs.extend(found)
            active_local = None
            active_context = found[-1]
            tail = line.split(active_context.raw, 1)[1] if active_context.raw and active_context.raw in line else ""
            _keep_context(contexts, active_context, tail)
            continue
        if active_context is not None and not _is_toplevel(line):
            _keep_context(contexts, active_context, line)
            continue
        if _ATTEMPT.search(line):
            unresolved.append(line)
            active_local = None
            active_context = None
    return ParseResult(refs, unresolved, local_bodies, course, title, due, tuple(notes), contexts)


def _take_title(
    value: str,
    title: str | None,
    course: str | None,
    due: str | None,
) -> tuple[str | None, str | None, str | None]:
    """Keep the numbered homework line. A later "continues on next page" is a footer."""
    text = value.strip()
    if re.search(r"\bcontinues?\b", text, re.I):
        return title or text, course, due
    paired = _TITLE_COURSE.match(text)
    if paired:
        text = paired.group(1).strip()
        if not course:
            course = paired.group(2).strip()
    due_in = _TITLE_DUE.search(text)
    if due_in:
        if not due:
            due = due_in.group(1).strip()
        text = text[: due_in.start()].strip(" ,")
    if title and re.search(r"\d", title) and text:
        return title, course, due
    return text or title, course, due


def _is_toplevel(line: str) -> bool:
    """A new problem header, even when the sheet puts words after the id."""
    stripped = line.rstrip(" .")
    if _TOPLEVEL.match(line) is not None or _TOPLEVEL.match(stripped) is not None:
        return True
    if _H_ONE.match(line) or _LOCAL_PROBLEM.match(line):
        return True
    return False


def _metadata(line: str) -> tuple[str, str] | None:
    due = _DUE.match(line) or _TURN_IN.match(line)
    if due:
        return ("due", due.group(1).strip().rstrip("."))
    title = _TITLE.match(line)
    if title:
        return ("title", title.group(1).strip())
    code = _COURSE_CODE.match(line)
    if code:
        return ("course", code.group(1).strip())
    headed = _COURSE_LINE.match(line)
    if headed and not line.lower().startswith("homework"):
        return ("course", headed.group(1).strip())
    if line.lower().startswith("course:"):
        course = _COURSE.match(line)
        if course:
            return ("course", course.group(1).removeprefix("Course:").removeprefix("course:").strip())
    if _PROSE_SKIP.match(line):
        return ("skip", "")
    return None


def _keep_context(contexts: dict[int, str], ref: ProblemRef, line: str) -> None:
    """Remember sheet prose printed with a citation. Blank lines are skipped."""
    piece = line.strip()
    if not piece or ref.role == "local":
        return
    current = contexts.get(id(ref), "")
    contexts[id(ref)] = f"{current}\n{piece}".strip() if current else piece


def _append_body(bodies: dict[str, str], local_id: str, line: str) -> None:
    current = bodies.get(local_id, "")
    bodies[local_id] = f"{current}\n{line}".strip() if current else line


def _citations(
    line: str,
    chapter_ctx: int | None,
) -> tuple[list[ProblemRef], int | None, str | None, str]:
    """Return refs, updated chapter, active local id, and inline local body.

    The 2-tuple form is used by the body scanner; the 4-tuple by the line loop.
    """
    found, chapter_ctx, local_id, inline = _scan(line, chapter_ctx)
    return found, chapter_ctx, local_id, inline


def _scan(
    line: str,
    chapter_ctx: int | None,
) -> tuple[list[ProblemRef], int | None, str | None, str]:
    occupied: list[tuple[int, int]] = []
    placed: list[tuple[int, ProblemRef]] = []
    local_id: str | None = None
    inline = ""

    def overlaps(start: int, end: int) -> bool:
        return any(not (end <= left or start >= right) for left, right in occupied)

    def claim(start: int, end: int, ref: ProblemRef) -> None:
        if overlaps(start, end):
            return
        occupied.append((start, end))
        placed.append((start, ref))

    range_match = _H_RANGE.search(line)
    if range_match:
        start_n = int(range_match.group(1))
        end_n = int(range_match.group(2))
        if end_n >= start_n:
            for value in range(start_n, end_n + 1):
                ident = f"H-{value}"
                claim(range_match.start(), range_match.end(), _local(ident, range_match.group(0)))
            # One span, many refs: claim() drops later ones as overlaps. Add them raw.
            occupied.clear()
            placed.clear()
            for value in range(start_n, end_n + 1):
                ident = f"H-{value}"
                placed.append((range_match.start(), _local(ident, range_match.group(0))))
            occupied.append((range_match.start(), range_match.end()))

    hash_match = _CHAPTER_HASH.search(line)
    if hash_match and not overlaps(hash_match.start(), hash_match.end()):
        chapter_ctx = int(hash_match.group(1))
        body = hash_match.group(2)
        base = hash_match.start(2)
        for item in _HASH_ITEM.finditer(body):
            chapter = int(item.group(1))
            number = int(item.group(2))
            parts = _split_parts(item.group(3) or "")
            raw = item.group(0).rstrip(" .,;*")
            claim(
                base + item.start(),
                base + item.end(),
                _book(chapter, None, number, "question", parts, None, raw),
            )

    section_match = _SECTION_LIST.search(line)
    if section_match and not overlaps(section_match.start(), section_match.end()):
        chapter = int(section_match.group(1))
        section = int(section_match.group(2))
        numbers = _number_list(section_match.group(3))
        if numbers:
            for number in numbers:
                placed.append(
                    (
                        section_match.start(),
                        _book(
                            chapter,
                            section,
                            number,
                            "exercise",
                            (),
                            None,
                            section_match.group(0),
                        ),
                    )
                )
            occupied.append((section_match.start(), section_match.end()))

    chapter_problems = _CHAPTER_PROBLEMS.search(line)
    if chapter_problems and not overlaps(chapter_problems.start(), chapter_problems.end()):
        chapter = int(chapter_problems.group(1))
        chapter_ctx = chapter
        numbers = _number_list(chapter_problems.group(2))
        if numbers:
            for number in numbers:
                placed.append(
                    (
                        chapter_problems.start(),
                        _book(chapter, None, number, "problem", (), None, chapter_problems.group(0)),
                    )
                )
            occupied.append((chapter_problems.start(), chapter_problems.end()))

    parity = _ODD_EVEN.search(line)
    if parity and not overlaps(parity.start(), parity.end()):
        kind = parity.group(1).lower()
        chapter = int(parity.group(2))
        section = int(parity.group(3))
        first = int(parity.group(4))
        last = int(parity.group(5))
        for number in range(first, last + 1):
            if kind == "odd" and number % 2 == 0:
                continue
            if kind == "even" and number % 2 == 1:
                continue
            placed.append(
                (
                    parity.start(),
                    _book(chapter, section, number, "problem", (), None, parity.group(0)),
                )
            )
        occupied.append((parity.start(), parity.end()))

    pages = _PAGES.search(line)
    if pages and not overlaps(pages.start(), pages.end()):
        start_page = int(pages.group(1))
        end_page = int(pages.group(2)) if pages.group(2) else None
        page: int | tuple[int, int] = (start_page, end_page) if end_page else start_page
        numbers = [int(value) for value in re.findall(r"#\s*(\d+)", pages.group(3))]
        if numbers:
            for number in numbers:
                placed.append(
                    (pages.start(), _book(None, None, number, "problem", (), page, pages.group(0)))
                )
            occupied.append((pages.start(), pages.end()))

    single = _CH_SINGLE.search(line)
    if single and not overlaps(single.start(), single.end()):
        chapter = int(single.group(1))
        chapter_ctx = chapter
        claim(
            single.start(),
            single.end(),
            _book(chapter, None, int(single.group(2)), "problem", (), None, single.group(0)),
        )

    for match in _CONCEPTUAL_CH.finditer(line):
        if overlaps(match.start(), match.end()):
            continue
        chapter_ctx = int(match.group(1))
        claim(
            match.start(),
            match.end(),
            _book(chapter_ctx, None, int(match.group(2)), "conceptual", (), None, match.group(0)),
        )

    for match in _APPLIED.finditer(line):
        if overlaps(match.start(), match.end()):
            continue
        claim(
            match.start(),
            match.end(),
            _book(chapter_ctx, None, int(match.group(1)), "exercise", (), None, match.group(0), "Applied"),
        )

    for match in _CONCEPTUAL.finditer(line):
        if overlaps(match.start(), match.end()):
            continue
        claim(
            match.start(),
            match.end(),
            _book(chapter_ctx, None, int(match.group(1)), "conceptual", (), None, match.group(0)),
        )

    for match in _PAGE_RANGE_Q.finditer(line):
        if overlaps(match.start(), match.end()):
            continue
        page_span = (int(match.group(1)), int(match.group(2)))
        if match.group(3):
            claim(
                match.start(),
                match.end(),
                _book(
                    int(match.group(3)),
                    int(match.group(4)),
                    int(match.group(5)),
                    "question",
                    (),
                    page_span,
                    match.group(0),
                ),
            )
        else:
            claim(
                match.start(),
                match.end(),
                _book(None, None, None, "question", (), page_span, match.group(0)),
            )

    for match in _PAGE_Q.finditer(line):
        if overlaps(match.start(), match.end()):
            continue
        claim(
            match.start(),
            match.end(),
            _book(
                int(match.group(2)),
                int(match.group(3)),
                int(match.group(4)),
                "question",
                (),
                int(match.group(1)),
                match.group(0),
            ),
        )

    local_header = _LOCAL_PROBLEM.match(line)
    if local_header and not overlaps(0, len(line)) and not re.match(r"\d", local_header.group(2)):
        local_id = local_header.group(1)
        inline = local_header.group(2).strip()
        claim(0, len(line), _local(local_id, line))

    h_one = _H_ONE.search(line)
    if h_one and not overlaps(h_one.start(), h_one.end()):
        local_id = h_one.group(1).upper()
        inline = h_one.group(2).strip()
        claim(h_one.start(), h_one.end(), _local(local_id, h_one.group(0)))

    for match in _LABELED.finditer(line):
        if overlaps(match.start(), match.end()):
            continue
        role, variant = _role(match.group(1))
        third = match.group(4)
        if third is None:
            chapter: int | None = int(match.group(2))
            section: int | None = None
            number: int | None = int(match.group(3))
            if role == "conceptual":
                chapter = chapter_ctx if chapter_ctx is not None else int(match.group(2))
                # "Conceptual Exercise 7" is exercise 7, not chapter.section  from the keyword path.
                # The labeled form "Conceptual Exercise 7" has only one number in group 3
                # when written as a single integer. Two-part "Conceptual Exercise 4.7"
                # is still exercise 7 of an explicit chapter if the user wrote 4.7.
                if match.group(1).lower().startswith("conceptual") and third is None:
                    # group2.group3 was parsed as chapter.number already when two numbers exist.
                    pass
        else:
            chapter = int(match.group(2))
            section = int(match.group(3))
            number = int(third)
        if role == "conceptual" and third is None and _single_conceptual(match.group(0)):
            number = int(match.group(2))
            chapter = chapter_ctx
            section = None
        parts = _split_parts(match.group(5) or "")
        claim(
            match.start(),
            match.end(),
            _book(chapter, section, number, role, parts, None, match.group(0), variant),
        )

    for match in _BARE.finditer(line):
        if overlaps(match.start(), match.end()):
            continue
        claim(
            match.start(),
            match.end(),
            _book(
                int(match.group(1)),
                int(match.group(2)),
                int(match.group(3)),
                "problem",
                (),
                None,
                match.group(0),
            ),
        )

    placed.sort(key=lambda item: item[0])
    refs = [ref for _, ref in placed]
    return refs, chapter_ctx, local_id, inline


def _single_conceptual(raw: str) -> bool:
    """True when the label is 'Conceptual Exercise 7' rather than 'Conceptual Exercise 4.7'."""
    return re.search(r"conceptual\s+exercise\s+\d+\s*$", raw, re.I) is not None and "." not in raw.split()[-1]


def _role(label: str) -> tuple[str, str | None]:
    key = re.sub(r"\s+", " ", label.strip().lower())
    table = {
        "example": ("example", None),
        "try it": ("tryit", None),
        "tryit": ("tryit", None),
        "exercise": ("exercise", None),
        "review exercise": ("exercise", "Review"),
        "section exercise": ("exercise", "Section"),
        "conceptual exercise": ("conceptual", None),
        "question": ("question", None),
        "problem": ("problem", None),
    }
    return table.get(key, ("problem", None))


def _book(
    chapter: int | None,
    section: int | None,
    number: int | None,
    role: str,
    parts: tuple[str, ...],
    page: int | tuple[int, int] | None,
    raw: str,
    variant: str | None = None,
) -> ProblemRef:
    return ProblemRef(
        chapter=chapter,
        section=section,
        number=number,
        role=role,
        parts=parts,
        page=page,
        raw=raw.strip(),
        local_id=None,
        variant=variant,
    )


def _local(local_id: str, raw: str) -> ProblemRef:
    return ProblemRef(
        chapter=None,
        section=None,
        number=None,
        role="local",
        parts=(),
        page=None,
        raw=raw.strip(),
        local_id=local_id,
    )


def _split_parts(inner: str) -> tuple[str, ...]:
    text = inner.strip()
    if not text:
        return ()
    if re.fullmatch(r"[A-Za-z](?:\s*,\s*[A-Za-z])*", text):
        return tuple(part.strip().lower() for part in text.split(","))
    return _letters(text)


def _letters(text: str) -> tuple[str, ...]:
    return tuple(letter.lower() for letter in re.findall(r"\(([a-z])\)", text, re.I)) or tuple(
        part.strip().lower() for part in text.split(",") if part.strip()
    )


def _number_list(text: str) -> list[int] | None:
    cleaned = text.strip().rstrip(".")
    if not cleaned:
        return None
    pieces = re.split(r"\s*,\s*|\s+and\s+", cleaned)
    numbers: list[int] = []
    for piece in pieces:
        piece = piece.strip().rstrip(".")
        if not piece:
            continue
        span = re.fullmatch(r"(\d+)\s*-\s*(\d+)\*?", piece)
        if span:
            start = int(span.group(1))
            end = int(span.group(2))
            if end < start or end - start > 400:
                return None
            numbers.extend(range(start, end + 1))
            continue
        single = re.fullmatch(r"#?\s*(\d+)\*?", piece)
        if single:
            numbers.append(int(single.group(1)))
            continue
        return None
    return numbers


def _strip_parts(line: str) -> tuple[str, tuple[str, ...]]:
    match = _PARTS_CLAUSE.search(line)
    if not match:
        return line, ()
    parts = _letters(match.group(1))
    stripped = (line[: match.start()] + line[match.end() :]).strip(" .;")
    return stripped, parts


def _apply_parts(refs: list[ProblemRef], parts: tuple[str, ...]) -> None:
    if not refs or not parts:
        return
    last = refs[-1]
    if last.parts:
        return
    refs[-1] = replace(last, parts=parts)


# Body scanner uses a smaller return. Keep the name used above honest.
def _citations_for_body(line: str, chapter_ctx: int | None) -> tuple[list[ProblemRef], int | None]:
    found, chapter_ctx, _local_id, _inline = _scan(line, chapter_ctx)
    return found, chapter_ctx
