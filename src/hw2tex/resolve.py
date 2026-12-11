"""Match homework refs to indexed textbook objects and attach what they name.

A hit is the indexed object for that role and exact number tuple. Named
tables, case studies, figures, and theorems are read back from ``index.lookup``
and ``index.named``. A citation does not scan the book.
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
    ("exercise", re.compile(r"(?<!Review\s)(?<!Section\s)\bExercise\s+(\d+(?:\.\d+)*)", re.I), None),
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


def resolve_refs(
    refs: list[ProblemRef],
    index: TextbookIndex,
    local_bodies: dict[str, str] | None = None,
) -> list[ResolvedProblem]:
    """Resolve refs in homework order. Locals keep their sheet text."""
    bodies = local_bodies or {}
    resolved: list[ResolvedProblem] = []
    for ref in refs:
        if ref.role == "local":
            body = bodies.get(ref.local_id or "", "")
            resolved.append(
                ResolvedProblem(
                    ref=ref,
                    status="local",
                    match=None,
                    attachments=[],
                    near=[],
                    local_body=body,
                )
            )
            continue
        key = ref_numbers(ref)
        near = _near(index, key)
        match = _select(ref, index, key)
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
                local_body="",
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


def _select(
    ref: ProblemRef,
    index: TextbookIndex,
    key: tuple[str, ...],
) -> IndexedObject | None:
    if not key:
        return None
    roles = _ROLE_PREFERENCE.get(ref.role, ("question", "exercise", "problem"))
    variant = _variant(ref)
    for role in roles:
        for obj in index.with_role(role, key):
            if _page_ok(ref, obj) and _variant_ok(ref, obj, variant):
                return obj
    return None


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


def _attach(root: IndexedObject, index: TextbookIndex) -> list[Attachment]:
    """Attach each named object once, then its figure box. Cycles stop."""
    attachments: list[Attachment] = []
    seen_graphics: set[tuple[str, int, tuple[float, float, float, float]]] = set()
    visited = {_identity(root)}
    queue = [root.text]
    while queue:
        text = queue.pop(0)
        for obj in _mentioned_objects(text, index):
            ident = _identity(obj)
            if ident in visited or obj.role not in _ATTACH_ROLES:
                continue
            visited.add(ident)
            attachments.append(_from_object(obj))
            _append_graphics(obj, attachments, seen_graphics)
            queue.append(obj.text)
        for obj in _named_theorems(text, index):
            ident = _identity(obj)
            if ident in visited:
                continue
            visited.add(ident)
            attachments.append(_from_object(obj))
            _append_graphics(obj, attachments, seen_graphics)
            queue.append(obj.text)
    _append_graphics(root, attachments, seen_graphics)
    return attachments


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
    hits = index.with_role(role, numbers)
    if role == "exercise":
        if variant == "Review":
            hits = [obj for obj in hits if obj.name == "Review"]
        elif variant == "Section":
            hits = [obj for obj in hits if obj.name == "Section"]
        else:
            hits = [obj for obj in hits if obj.name in (None, "", "Exercise")]
    return hits[0] if hits else None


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
        text=obj.text,
        page=obj.page,
        bbox=obj.bbox,
        numbers=obj.numbers,
        name=obj.name,
    )


def _identity(obj: IndexedObject) -> tuple[str, tuple[str, ...], str]:
    return (obj.role, obj.numbers, obj.name or "")


def _low_confidence(text: str) -> bool:
    return "\ufffd" in text or "???" in text
