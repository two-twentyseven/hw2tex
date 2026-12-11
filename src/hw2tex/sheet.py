"""Pass table cells and figure crops through to the sheet renderer.

Larsen and Verstraete layout stays in ``hw2tex.latex``. Header lines are
already stored on ``ParseResult.notes`` and printed from there.
"""

from __future__ import annotations

from dataclasses import replace

from hw2tex.config import BookConfig
from hw2tex.latex import render_sheet as _render_sheet
from hw2tex.models import Attachment, ParseResult, ResolvedProblem

__all__ = ["render_sheet"]


def render_sheet(
    resolved: list[ResolvedProblem] | ResolvedProblem,
    title: str | None = None,
    parsed: ParseResult | None = None,
    config: BookConfig | None = None,
    family: str | None = None,
) -> str:
    """Copy attachment cells and crops, then render. ``family`` is unused."""
    del config, family
    items = [resolved] if isinstance(resolved, ResolvedProblem) else list(resolved)
    prepared = [_prepare(item) for item in items]
    return _render_sheet(prepared, title=title, parsed=parsed)


def _prepare(item: ResolvedProblem) -> ResolvedProblem:
    attachments = [_pass_through(attachment) for attachment in item.attachments]
    if attachments == list(item.attachments):
        return item
    return ResolvedProblem(
        ref=item.ref,
        status=item.status,
        match=item.match,
        attachments=attachments,
        near=list(item.near),
        local_body=item.local_body,
        low_confidence=item.low_confidence,
    )


def _pass_through(raw: object) -> Attachment:
    image = _image_of(raw)
    text = str(getattr(raw, "text", "") or "")
    name = getattr(raw, "name", None)
    grid = _grid(getattr(raw, "cells", None))
    if grid and grid not in text:
        if not text.strip():
            text = grid
        elif "\n" not in text and "\t" not in text and not name and len(text) <= 80:
            name = text.strip()
            text = grid
        else:
            text = f"{text.rstrip()}\n{grid}"
    label = None if name is None else str(name)
    if isinstance(raw, Attachment) and text == (raw.text or "") and image == raw.image_path and label == raw.name:
        return raw
    if isinstance(raw, Attachment):
        return replace(raw, text=text, name=label, image_path=image)
    return Attachment(
        kind=str(getattr(raw, "kind", "note") or "note"),
        text=text,
        page=getattr(raw, "page", None),
        bbox=getattr(raw, "bbox", None),
        numbers=tuple(getattr(raw, "numbers", ()) or ()),
        name=label,
        image_path=image,
    )


def _image_of(raw: object) -> str | None:
    for field in ("image_path", "crop", "path"):
        value = getattr(raw, field, None)
        if isinstance(value, str) and value.strip():
            return value.replace("\\", "/")
    return None


def _grid(cells: object) -> str:
    if not cells:
        return ""
    rows: list[str] = []
    for row in cells:  # type: ignore[union-attr]
        if isinstance(row, str):
            piece = row.strip()
        else:
            piece = "\t".join(str(cell).strip() for cell in row)
        if piece:
            rows.append(piece)
    return "\n".join(rows)
