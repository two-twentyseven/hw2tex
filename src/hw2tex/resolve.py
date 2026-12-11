"""Match homework refs to indexed textbook objects and attach what they name.

A hit is the indexed object for that role and exact number tuple. Named
tables, case studies, figures, and theorems are read back from ``index.lookup``
and ``index.named``. A citation does not scan the book. Theorem 2.1 is not
Theorem 2.10 or Theorem 2.1.1. A cited theorem, lemma, definition, or corollary
is the statement itself: the chain does not continue into later results. A name
that is not in the index is marked missing and is not invented.
"""

from __future__ import annotations

import re

from hw2tex.models import (
    Attachment,
    IndexedObject,
    ProblemRef,
    ResolvedProblem,
    TextbookIndex,
)

_ROLE_PREFERENCE = {
    "example": ("example",),
    "tryit": ("tryit",),
    "question": ("question",),
    "exercise": ("exercise",),
    "conceptual": ("conceptual",),
    "problem": ("question", "exercise", "problem"),
    "local": (),
}

_MENTIONS: tuple[tuple[str, re.Pattern[str], str | None], ...] = (
    ("exercise", re.compile(r"\bReview\s+Exercise\s+(\d+(?:\.\d+)*)", re.I), "Review"),
    ("exercise", re.compile(r"\bSection\s+Exercise\s+(\d+(?:\.\d+)*)", re.I), "Section"),
    ("tryit", re.compile(r"\bTry\s*It\s+(\d+(?:\.\d+)*)", re.I), None),
    ("example", re.compile(r"\bExample\s+(\d+(?:\.\d+)*)", re.I), None),
    ("exercise", re.compile(r"(?<!Review\s)(?<!Section\s)(?<!Conceptual\s)\bExercise\s+(\d+(?:\.\d+)*)", re.I), None),
    ("case", re.compile(r"\bCase\s+Study\s+(\d+(?:\.\d+)*)", re.I), None),
    ("question", re.compile(r"\bQuestion\s+(\d+(?:\.\d+)*)", re.I), None),
    ("problem", re.compile(r"\bProblem\s+(\d+(?:\.\d+)*)", re.I), None),
    ("theorem", re.compile(r"\bTheorem\s+(\d+(?:\.\d+)*)", re.I), None),
    ("lemma", re.compile(r"\bLemma\s+(\d+(?:\.\d+)*)", re.I), None),
    ("definition", re.compile(r"\bDefinition\s+(\d+(?:\.\d+)*)", re.I), None),
    ("corollary", re.compile(r"\bCorollary\s+(\d+(?:\.\d+)*)", re.I), None),
    ("figure", re.compile(r"\bFigure\s+(\d+(?:\.\d+)*)", re.I), None),
    ("table", re.compile(r"\bTable\s+(\d+(?:\.\d+)*)", re.I), None),
)

# Roles a bare number may land on. An example is never chosen for a bare number.
_LOOKUP_ROLES = (
    "question",
    "exercise",
    "problem",
    "example",
    "tryit",
    "conceptual",
    "theorem",
    "lemma",
    "definition",
    "corollary",
    "figure",
    "table",
    "case",
)

_ATTACH_ROLES = {
    "theorem",
    "lemma",
    "definition",
    "corollary",
    "figure",
    "table",
    "exercise",
    "question",
    "problem",
    "example",
    "tryit",
    "case",
}
# A cited statement is attached once. Its own text is not a new chain, so a
# later theorem is not pulled just because it follows Theorem 2.1.
_STOP_ROLES = frozenset({"theorem", "lemma", "definition", "corollary"})
_NAMED_CITE = re.compile(
    r"\b([A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*){0,4}'s\s+Theorem)\b"
)

# Numbered objects the homework problem must carry onto the sheet.
_CHAIN_ROLES = {"exercise", "question", "theorem", "lemma", "definition", "corollary"}

_ROLE_TITLES = {
    "exercise": "Exercise",
    "question": "Question",
    "problem": "Problem",
    "theorem": "Theorem",
    "lemma": "Lemma",
    "definition": "Definition",
    "corollary": "Corollary",
    "example": "Example",
    "tryit": "Try It",
}

# Exercises and questions repeat their label in the indexed line. Theorems,
# lemmas, definitions, and corollaries store the statement; a leftover label
# is removed once so the sheet does not print it twice.
_STATEMENT_ROLES = {"theorem", "lemma", "definition", "corollary"}
_EXERCISE_LABEL_ROLES = {"exercise", "question", "problem"}


def resolve_refs(
    refs: list[ProblemRef],
    index: TextbookIndex,
    local_bodies: dict[str, str] | None = None,
    contexts: dict[int, str] | None = None,
) -> list[ResolvedProblem]:
    """Resolve refs in homework order. Locals keep their sheet text."""
    bodies = local_bodies or {}
    sheet_context = contexts or {}
    resolved: list[ResolvedProblem] = []
    for ref in refs:
        if ref.role == "local":
            body = bodies.get(ref.local_id or "", "")
            expanded, attachments = _expand_local(body, index)
            resolved.append(
                ResolvedProblem(
                    ref=ref,
                    status="local",
                    match=None,
                    attachments=attachments,
                    near=[],
                    local_body=expanded,
                )
            )
            continue
        key = ref_numbers(ref)
        near = _near(index, key)
        match = _select(ref, index, key)
        context = sheet_context.get(id(ref), "")
        if match is None:
            match = _select_by_context(ref, index, context)
        if match is None:
            resolved.append(
                ResolvedProblem(ref, "unresolved", None, [], near, "", False)
            )
            continue
        attachments = _attach(match, index)
        resolved.append(
            ResolvedProblem(
                ref=ref,
                status="resolved",
                match=match,
                attachments=attachments,
                near=[obj for obj in near if obj is not match],
                local_body=_extra_sheet_context(match.text, context),
                low_confidence=_low_confidence(match.text),
            )
        )
    return resolved


def ref_numbers(ref: ProblemRef) -> tuple[str, ...]:
    """Exact number tuple. Theorem 2.1 is not Theorem 2.10."""
    if ref.chapter is not None and ref.section is not None and ref.number is not None:
        return (str(ref.chapter), str(ref.section), str(ref.number))
    if ref.chapter is not None and ref.number is not None:
        return (str(ref.chapter), str(ref.number))
    if ref.number is not None:
        return (str(ref.number),)
    return ()


def find_mentions(text: str) -> list[tuple[str, tuple[str, ...], str | None]]:
    """Numbered labels cited in ``text``. Longer labels win over prefixes."""
    hits: list[tuple[int, int, str, tuple[str, ...], str | None]] = []
    for role, pattern, variant in _MENTIONS:
        for match in pattern.finditer(text):
            numbers = tuple(match.group(1).split("."))
            span = (match.start(), match.end())
            if any(not (span[1] <= left or span[0] >= right) for left, right, *_rest in hits):
                continue
            hits.append((span[0], span[1], role, numbers, variant))
    hits.sort(key=lambda item: item[0])
    return [(role, numbers, variant) for _start, _end, role, numbers, variant in hits]


_CONTEXT_STOP = re.compile(r"^(?:answer|solution|proof)\b", re.I)
_CONTEXT_WORD = re.compile(r"[a-z]{5,}")


def _select_by_context(
    ref: ProblemRef,
    index: TextbookIndex,
    context: str,
) -> IndexedObject | None:
    """Pick a chapter-less citation when the sheet's own sentence identifies it.

    "Conceptual Exercise 7" occurs in several chapters. The words printed under
    that line choose the chapter. A tie, or a chapter that was already required,
    does not guess.
    """
    if ref.chapter is not None or ref.number is None or not context.strip():
        return None
    leaf = str(ref.number)
    roles = _ROLE_PREFERENCE.get(ref.role, ("question", "exercise", "problem"))
    candidates = [
        obj
        for obj in index.objects
        if obj.role in roles and obj.numbers and obj.numbers[-1] == leaf
    ]
    if not candidates:
        return None
    words = _CONTEXT_WORD.findall(context.lower())
    if len(words) < 4:
        return None

    def score(obj: IndexedObject) -> int:
        text = obj.text.lower()
        return sum(1 for word in words if word in text)

    ranked = sorted(candidates, key=score, reverse=True)
    best = score(ranked[0])
    second = score(ranked[1]) if len(ranked) > 1 else 0
    if best >= 4 and best >= second + 2:
        return ranked[0]
    return None


def _extra_sheet_context(book: str, context: str) -> str:
    """Keep a sheet note that is not already the book statement.

    Lines that repeat the textbook problem are dropped. A line that starts an
    answer is dropped, and so is everything after it. Given values such as
    "you can directly use x-bar = 15" stay.
    """
    if not context.strip():
        return ""
    book_text = book.lower()
    kept: list[str] = []
    for line in context.replace("\r\n", "\n").split("\n"):
        piece = line.strip()
        if not piece:
            continue
        if _CONTEXT_STOP.match(piece):
            break
        piece = _BOOK_POINTER.sub("", piece).strip()
        if not piece:
            continue
        words = _CONTEXT_WORD.findall(piece.lower())
        if words:
            overlap = sum(1 for word in words if word in book_text)
            if overlap >= max(2, (len(words) * 3) // 5):
                continue
        elif not re.search(r"\d", piece):
            continue
        # A copied table cell ("X1", "Red", "0") is already in the book statement.
        tokens = piece.split()
        folded = book.replace("−", "-").replace("–", "-").replace("—", "-")
        if len(tokens) <= 3 and len(piece) <= 24 and all(
            re.search(
                rf"(?<!\w){re.escape(token.replace('−', '-').replace('–', '-').replace('—', '-'))}(?!\w)",
                folded,
                re.I,
            )
            for token in tokens
        ):
            continue
        kept.append(piece)
    return "\n".join(kept)


def _select(
    ref: ProblemRef,
    index: TextbookIndex,
    key: tuple[str, ...],
) -> IndexedObject | None:
    if not key:
        return None
    roles = _ROLE_PREFERENCE.get(ref.role, ("question", "exercise", "problem"))
    variant = _variant(ref)
    found: list[IndexedObject] = []
    for role in roles:
        for obj in index.with_role(role, key):
            if _page_ok(ref, obj) and _variant_ok(ref, obj, variant):
                found.append(obj)
    if not found:
        return None
    # The same number can be indexed twice. Keep the copy that has the statement.
    found.sort(key=lambda obj: (len(obj.text), len(obj.graphics)), reverse=True)
    return found[0]


def _near(index: TextbookIndex, key: tuple[str, ...]) -> list[IndexedObject]:
    if not key:
        return []
    hits: list[IndexedObject] = []
    for role in _LOOKUP_ROLES:
        hits.extend(index.with_role(role, key))
    return sorted(hits, key=lambda obj: (obj.role, obj.page, obj.name or "", obj.text))


def _variant(ref: ProblemRef) -> str | None:
    if ref.variant:
        return ref.variant
    raw = ref.raw.lower()
    if "review exercise" in raw:
        return "Review"
    if "section exercise" in raw:
        return "Section"
    return None


def _variant_ok(ref: ProblemRef, obj: IndexedObject, variant: str | None) -> bool:
    if obj.role != "exercise":
        return True
    if variant == "Review":
        return obj.name == "Review"
    if variant == "Section":
        return obj.name == "Section"
    if variant == "Applied":
        return obj.name == "Applied"
    if ref.role in {"exercise", "problem"}:
        return obj.name in (None, "", "Exercise")
    return True


def _page_ok(ref: ProblemRef, obj: IndexedObject) -> bool:
    """A printed page filters. A mismatch does not promote another role."""
    if ref.page is None:
        return True
    printed = set(obj.printed_pages)
    if isinstance(ref.page, tuple):
        start, end = ref.page
        return any(start <= page <= end for page in printed)
    return ref.page in printed


# A homework sentence may send the student to the book. Once the cited
# statement is on the sheet, that pointer is removed.
_BOOK_POINTER = re.compile(
    r"\s+\b(?:from|in)\s+the\s+(?:book|textbook)\b",
    re.I,
)
_DATA_ROLES = _CHAIN_ROLES | {"figure", "table", "case"}


def _attach(root: IndexedObject, index: TextbookIndex) -> list[Attachment]:
    """Close the citation chain of ``root``.

    Start at the homework problem. Pull each cited exercise, question,
    theorem, lemma, definition, or corollary once from the index. A theorem,
    lemma, definition, or corollary is the statement: its text is not scanned
    for later results. Exercises and questions still open their own citations.
    A cycle stops. A cited name that is not in the index is marked missing
    and is not invented.
    """
    attachments: list[Attachment] = []
    seen_graphics: set[tuple[str, int, tuple[float, float, float, float]]] = set()
    visited = {_identity(root)}
    noted_missing: set[tuple[str, tuple[str, ...], str]] = set()
    _walk_citations([root.text], index, attachments, visited, noted_missing, seen_graphics)
    _append_graphics(root, attachments, seen_graphics)
    _take_companions(root, index, visited, attachments, seen_graphics)
    return attachments


def _take_companions(
    obj: IndexedObject,
    index: TextbookIndex,
    visited: set[tuple[str, tuple[str, ...], str]],
    attachments: list[Attachment],
    seen_graphics: set[tuple[str, int, tuple[float, float, float, float]]],
) -> None:
    """A question and the figure or table with its number are the same problem's data."""
    if obj.role in {"figure", "table"} or not obj.numbers:
        return
    for role in ("figure", "table"):
        hits = list(index.with_role(role, obj.numbers))
        # Question 11.3.1 is not Table 11.3.1. A companion shares the page.
        nearby = [hit for hit in hits if abs(hit.page - obj.page) <= 2]
        if not nearby:
            continue
        best = max(nearby, key=lambda item: (len(item.text), len(item.graphics)))
        _take(best, visited, attachments, seen_graphics)


def _expand_local(body: str, index: TextbookIndex) -> tuple[str, list[Attachment]]:
    """Inline book citations named by a local problem.

    ``Do Question 3.3 from the book`` becomes the question statement plus the
    table, figure, theorem, or definition it needs. A cycle stops. A number
    the index does not have is marked missing and is not invented.
    """
    attachments: list[Attachment] = []
    seen_graphics: set[tuple[str, int, tuple[float, float, float, float]]] = set()
    visited: set[tuple[str, tuple[str, ...], str]] = set()
    noted_missing: set[tuple[str, tuple[str, ...], str]] = set()
    _walk_citations(
        [body],
        index,
        attachments,
        visited,
        noted_missing,
        seen_graphics,
        missing_roles=_DATA_ROLES,
    )
    return _strip_book_pointers(body), attachments


def _walk_citations(
    queue: list[str],
    index: TextbookIndex,
    attachments: list[Attachment],
    visited: set[tuple[str, tuple[str, ...], str]],
    noted_missing: set[tuple[str, tuple[str, ...], str]],
    seen_graphics: set[tuple[str, int, tuple[float, float, float, float]]],
    missing_roles: frozenset[str] | set[str] = _CHAIN_ROLES,
) -> None:
    """Attach each cited object once. Theorems are statements, so their text stops."""
    pending = list(queue)
    while pending:
        text = pending.pop(0)
        for role, numbers, variant in find_mentions(text):
            obj = _lookup(index, role, numbers, variant)
            if obj is None:
                if role in missing_roles:
                    _note_missing(attachments, noted_missing, role, numbers, variant)
                continue
            if _take(obj, visited, attachments, seen_graphics):
                _take_companions(obj, index, visited, attachments, seen_graphics)
                if obj.role not in _STOP_ROLES:
                    pending.append(obj.text)
        for obj in _named_theorems(text, index):
            _take(obj, visited, attachments, seen_graphics)
        _note_missing_names(text, index, attachments, noted_missing)


def _strip_book_pointers(body: str) -> str:
    """Drop "from the book" once that sentence names a citation."""
    kept: list[str] = []
    for line in body.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if find_mentions(line):
            line = _BOOK_POINTER.sub("", line)
            line = re.sub(r"[ \t]{2,}", " ", line).strip()
        kept.append(line)
    return "\n".join(kept).strip()


def _take(
    obj: IndexedObject,
    visited: set[tuple[str, tuple[str, ...], str]],
    attachments: list[Attachment],
    seen_graphics: set[tuple[str, int, tuple[float, float, float, float]]],
) -> bool:
    """Keep ``obj`` once. Return whether its own citations still need a walk."""
    ident = _identity(obj)
    if ident in visited or obj.role not in _ATTACH_ROLES:
        return False
    visited.add(ident)
    attachments.append(_from_object(obj))
    _append_graphics(obj, attachments, seen_graphics)
    return True


def _note_missing(
    attachments: list[Attachment],
    noted: set[tuple[str, tuple[str, ...], str]],
    role: str,
    numbers: tuple[str, ...],
    variant: str | None,
) -> None:
    """Record a cited object the index does not have. Do not invent its text."""
    key = (role, numbers, variant or "")
    if key in noted:
        return
    noted.add(key)
    attachments.append(
        Attachment(
            kind=role,
            text="",
            numbers=numbers,
            name=_chain_label(role, numbers, variant),
            missing=True,
        )
    )


def _note_missing_names(
    text: str,
    index: TextbookIndex,
    attachments: list[Attachment],
    noted: set[tuple[str, tuple[str, ...], str]],
) -> None:
    """A named theorem that is not in the index is missing. Do not invent it."""
    found = {(obj.name or "").casefold() for obj in _named_theorems(text, index)}
    for match in _NAMED_CITE.finditer(text):
        name = match.group(1)
        key = ("theorem", (), name.casefold())
        if name.casefold() in found or key in noted:
            continue
        noted.add(key)
        attachments.append(Attachment(kind="theorem", text="", name=name, missing=True))


def _mentioned_objects(text: str, index: TextbookIndex) -> list[IndexedObject]:
    found: list[IndexedObject] = []
    for role, numbers, variant in find_mentions(text):
        obj = _lookup(index, role, numbers, variant)
        if obj is not None:
            found.append(obj)
    return found


def _named_theorems(text: str, index: TextbookIndex) -> list[IndexedObject]:
    """Named results were stored once on the index. This does not walk the book."""
    named = getattr(index, "named", ())
    found: list[IndexedObject] = []
    for obj in named:
        name = obj.name or ""
        if name and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text):
            found.append(obj)
    return found


def _lookup(
    index: TextbookIndex,
    role: str,
    numbers: tuple[str, ...],
    variant: str | None,
) -> IndexedObject | None:
    """Exact role and number tuple from the index. 2.1 is not 2.10 or 2.1.1."""
    want = tuple(str(part) for part in numbers)
    hits = [obj for obj in index.with_role(role, want) if tuple(obj.numbers) == want]
    if role == "exercise":
        if variant == "Review":
            hits = [obj for obj in hits if obj.name == "Review"]
        elif variant == "Section":
            hits = [obj for obj in hits if obj.name == "Section"]
        elif variant == "Applied":
            hits = [obj for obj in hits if obj.name == "Applied"]
        else:
            hits = [obj for obj in hits if obj.name in (None, "", "Exercise")]
    if not hits:
        return None
    hits.sort(key=lambda obj: (len(obj.text), len(obj.graphics)), reverse=True)
    return hits[0]


def _append_graphics(
    obj: IndexedObject,
    attachments: list[Attachment],
    seen: set[tuple[str, int, tuple[float, float, float, float]]],
) -> None:
    """Keep the figure or table image box so a later step can crop it."""
    for graphic in obj.graphics:
        key = (graphic.kind, graphic.page, graphic.bbox)
        if key in seen:
            continue
        seen.add(key)
        numbers = obj.numbers if obj.role in {"figure", "table"} else ()
        attachments.append(
            Attachment(
                kind=graphic.kind,
                text="",
                page=graphic.page,
                bbox=graphic.bbox,
                numbers=numbers,
            )
        )


def _from_object(obj: IndexedObject) -> Attachment:
    return Attachment(
        kind=obj.role,
        text=_statement_text(obj),
        page=obj.page,
        bbox=obj.bbox,
        numbers=obj.numbers,
        name=obj.name,
    )


def _statement_text(obj: IndexedObject) -> str:
    """Textbook statement with the object's own label removed once.

    The sheet prints that label as the block heading. Leaving it in the
    statement repeats ``Definition 6.5. Definition 6.5``.
    """
    text = obj.text or ""
    if obj.role not in _STATEMENT_ROLES and obj.role not in _EXERCISE_LABEL_ROLES:
        return text
    label = _chain_label(obj.role, obj.numbers, obj.name if obj.role == "exercise" else None)
    match = re.match(rf"\s*{re.escape(label)}(?:\s*\.)?\s*", text, flags=re.IGNORECASE)
    if match is None:
        return text
    rest = text[match.end() :]
    return rest if rest.strip() else text


def _chain_label(role: str, numbers: tuple[str, ...], variant: str | None) -> str:
    title = _ROLE_TITLES.get(role, role[:1].upper() + role[1:] if role else "Item")
    if role == "exercise" and variant in {"Review", "Section"}:
        title = f"{variant} Exercise"
    joined = ".".join(numbers)
    if joined:
        return f"{title} {joined}"
    return title


def _identity(obj: IndexedObject) -> tuple[str, tuple[str, ...], str]:
    return (obj.role, obj.numbers, obj.name or "")


def _low_confidence(text: str) -> bool:
    return "\ufffd" in text or "???" in text


# A leading "Question 6.1" or "9.1.1" is the label the indexer already stored.
_LABEL_HEAD = re.compile(
    r"^(?:"
    r"(?:Review\s+Exercise|Section\s+Exercise|Conceptual\s+Exercise|Try\s*It|"
    r"Example|Exercise|Question|Problem)\s+\d+(?:\.\d+)*\s*[.◦∘°]?"
    r"|"
    r"\d+\.\d+\.\d+\.?"
    r"|"
    r"\d+\.(?=\s+[A-Z])"
    r")\s*",
    re.I,
)
_MARKED_TOKEN = re.compile(r"marked\s+(token-[a-z0-9-]+)", re.I)
_TOKEN_WORD = re.compile(r"\btoken-[a-z0-9-]+\b", re.I)
_FIGURE_KINDS = {"figure", "image", "drawing", "graphic", "plot"}


def missing_statement(body: str, attachments: list[Attachment] | tuple[Attachment, ...] = ()) -> str | None:
    """What is missing before this can be written as a normal problem.

    None means the statement is more than a repeated label and every sample,
    table, figure, matching, boundary, or ``marked token-...`` it names has
    cells or a figure crop attached. Otherwise the result is a short visible
    description, such as ``missing sample token-cedar-one``.
    """
    statement_blob = body
    named_missing: list[str] = []
    cells_numeric = _has_grid(body, numeric=True)
    cells_any = cells_numeric or _has_grid(body, numeric=False)
    for item in attachments:
        text = _attachment_text(item)
        if getattr(item, "missing", False):
            label = str(getattr(item, "name", "") or "").strip()
            if label:
                named_missing.append(label)
        elif (getattr(item, "kind", "") or "").lower() in _CHAIN_ROLES | {"example", "tryit", "case"}:
            if text.strip():
                statement_blob = f"{statement_blob}\n{text}"
        loose = _is_table(item)
        if _has_grid(text, numeric=True, loose=loose):
            cells_numeric = True
            cells_any = True
        elif _has_grid(text, numeric=False, loose=loose):
            cells_any = True
    core, label_count = _peel_leading(statement_blob)
    substantive = bool(core.strip()) and not _only_token(core)
    figure = _has_figure(attachments)
    tokens = _marked_tokens(statement_blob)
    gaps: list[str] = []
    for label in named_missing:
        gaps.append(label if label.lower().startswith("missing") else f"missing {label}")
    # The label twice, with nothing after it, is not a statement.
    if label_count >= 2 and not substantive:
        gaps.append("statement")
    elif not substantive and not (cells_any or figure):
        gaps.append("statement")
    low = statement_blob.lower()
    if re.search(r"\bsamples?\b", low) and not cells_any:
        gaps.append("sample")
    elif re.search(r"\btables?\b", low) and not cells_any:
        gaps.append("table")
    if re.search(r"\bfigures?\s+\d|\b(?:in|see)\s+(?:the\s+)?figures?\b", low) and not figure:
        gaps.append("figure")
    if re.search(r"\bmatchings?\b", low) and not (cells_any or figure):
        # A graph-theory matching is the problem itself. A matching that is
        # supposed to be a table or a sample still needs those cells.
        if re.search(r"\b(?:tables?|rows|samples?)\b", low):
            gaps.append("matching")
    if re.search(r"\bboundar(?:y|ies)\b", low) and re.search(r"\bfigures?\b", low):
        if not figure:
            gaps.append("boundary figure")
        if not cells_numeric:
            gaps.append("points")
    named = {"sample", "table", "figure", "matching", "boundary figure", "points"}
    if tokens and not (cells_any or figure) and not any(gap in named for gap in gaps):
        gaps.append("data " + " ".join(tokens))
    if not gaps:
        return None
    tail = (" " + " ".join(tokens)) if tokens else ""
    parts: list[str] = []
    for gap in gaps:
        if gap.lower().startswith("missing"):
            parts.append(gap)
        elif gap.startswith("data "):
            parts.append(f"missing {gap}")
        elif tail and gap != "statement":
            parts.append(f"missing {gap}{tail}")
        else:
            parts.append(f"missing {gap}")
    return ", ".join(dict.fromkeys(parts))


def problem_prose(body: str) -> str:
    """Drop leading copies of the problem label. Keep the statement and its rows."""
    rest, count = _peel_leading(body)
    text = rest if count else body
    text = re.sub(r"^[◦∘°.\s]+", "", text)
    text = re.sub(
        r"\(([a-z])\)\s*[|∣│]\s*",
        lambda match: f"\n({match.group(1)}) ",
        text,
        flags=re.I,
    )
    text = re.sub(r"(?m)^\s*\|\s*", "", text)
    text = re.sub(r"\bDRAFT\b", "", text)
    text = re.sub(r"(?<=[.!?])\s+\d{1,3}\s*$", "", text.strip())
    return text.strip()


def _peel_leading(body: str) -> tuple[str, int]:
    text = body.replace("\r\n", "\n").replace("\r", "\n").strip()
    count = 0
    while True:
        match = _LABEL_HEAD.match(text)
        if match is None:
            break
        count += 1
        text = text[match.end() :].lstrip()
    return text, count


def _only_token(core: str) -> bool:
    """True when nothing remains except a marker such as ``marked token-cedar-one``."""
    text = _TOKEN_WORD.sub(" ", core)
    text = re.sub(r"\bmarked\b", " ", text, flags=re.I)
    text = re.sub(r"[^A-Za-z0-9]+", " ", text)
    return text.strip() == ""


def _marked_tokens(body: str) -> list[str]:
    found: list[str] = []
    for match in _MARKED_TOKEN.finditer(body):
        token = match.group(1).lower()
        if token not in found:
            found.append(token)
    return found


def _attachment_text(raw: object) -> str:
    return str(getattr(raw, "text", "") or "")


def _is_table(raw: object) -> bool:
    return str(getattr(raw, "kind", "") or "").lower() in {"table", "data"}


def _has_figure(attachments: list[Attachment] | tuple[Attachment, ...]) -> bool:
    for raw in attachments:
        kind = str(getattr(raw, "kind", "") or "").lower()
        if kind not in _FIGURE_KINDS:
            continue
        if getattr(raw, "bbox", None) or getattr(raw, "image_path", None) or _attachment_text(raw).strip():
            return True
    return False


def _has_grid(text: str, *, numeric: bool, loose: bool = False) -> bool:
    """True when ``text`` has at least two rows of cells. Numeric grids contain a digit.

    ``loose`` also splits a table line on single spaces, which is how some
    text-layer rows come back. Prose stays on the strict split.
    """
    parsed: list[list[str]] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        cells = _row_cells(line)
        if cells is None and loose:
            parts = [part for part in line.split() if part]
            cells = parts if len(parts) >= 2 else None
        if cells is not None:
            parsed.append(cells)
    if len(parsed) < 2:
        return False
    counts: dict[int, int] = {}
    for row in parsed:
        counts[len(row)] = counts.get(len(row), 0) + 1
    width = max(counts, key=lambda item: (counts[item], -item))
    rows = [row for row in parsed if len(row) == width]
    if len(rows) < 2:
        return False
    if not numeric:
        return True
    return any(re.search(r"\d", cell) for row in rows for cell in row)


def _row_cells(line: str) -> list[str] | None:
    raw = line.strip()
    if not raw:
        return None
    if "|" in raw:
        parts = [part.strip() for part in raw.split("|")]
    elif "\t" in raw:
        parts = [part.strip() for part in raw.split("\t")]
    elif re.search(r" {2,}", raw):
        parts = [part.strip() for part in re.split(r" {2,}", raw)]
    else:
        return None
    parts = [part for part in parts if part]
    if len(parts) < 2:
        return None
    return parts
