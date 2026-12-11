"""Deterministic Overleaf LaTeX for resolved homework problems."""

from __future__ import annotations

import re

from hw2tex.models import Attachment, ParseResult, ResolvedProblem
from hw2tex.resolve import missing_statement, problem_prose

# Unicode replacements are restored after specials are escaped, so the dollars
# stay in math mode and the sheet compiles with pdfLaTeX.
_UNICODE = {
    "−": "-",
    "–": "--",
    "—": "---",
    "×": r"$\times$",
    "÷": r"$\div$",
    "·": r"$\cdot$",
    "±": r"$\pm$",
    "≤": r"$\leq$",
    "≥": r"$\geq$",
    "≠": r"$\neq$",
    "≈": r"$\approx$",
    "∈": r"$\in$",
    "∞": r"$\infty$",
    "∑": r"$\sum$",
    "∫": r"$\int$",
    "∏": r"$\prod$",
    "∂": r"$\partial$",
    "√": r"$\sqrt{}$",
    "π": r"$\pi$",
    "α": r"$\alpha$",
    "β": r"$\beta$",
    "γ": r"$\gamma$",
    "δ": r"$\delta$",
    "ε": r"$\epsilon$",
    "θ": r"$\theta$",
    "λ": r"$\lambda$",
    "μ": r"$\mu$",
    "σ": r"$\sigma$",
    "φ": r"$\phi$",
    "ω": r"$\omega$",
    "Γ": r"$\Gamma$",
    "Δ": r"$\Delta$",
    "Σ": r"$\Sigma$",
    "Ω": r"$\Omega$",
    "“": "``",
    "”": "''",
    "‘": "`",
    "’": "'",
    " ": " ",
}

_LINE_PART = re.compile(r"^\s*\(([a-z])\)\s*(.*)$", re.I)
_LINE_GROUP = re.compile(r"^\s*\(([a-z])\s*(?:-{1,3}|−|–|—)\s*([a-z])\)\s*(.*)$", re.I)
_LINE_LIST = re.compile(r"^\s*\(([a-z](?:\s*,\s*[a-z])+)\)\s*(.*)$", re.I)
_INLINE_PART = re.compile(r"(?<![\w])(?<!part )(?<!Part )\(([a-z])\)\s+", re.I)
_PREFACE = re.compile(
    r"^(?:relevant\s+(?:sections?|lecture\s+notes)\b|lecture\s+notes\s*:)",
    re.I,
)
_NOTE_ITEM = re.compile(r"^(\d+\.\d+)\s*:\s*(.*)$")
_GIVEN = re.compile(r"^\s*Given\s*:\s*(.*)$", re.I)
_CALLOUT = re.compile(r"^(Note|Hint)\s*:\s*(.*)$", re.I)
_SUBSCRIPT = re.compile(r"(?<![\w\\])([A-Za-z])\\_([A-Za-z0-9]+)")
_HYPOTHESIS = re.compile(r"H\\_(\d+)\s*:")
_BOOK_PAGE = re.compile(r"^(.+?)\s+pages?\s+\d", re.I)
_SKIP_BOOK = {
    "section",
    "chapter",
    "question",
    "problem",
    "exercise",
    "example",
    "review",
}
_FIGURE_KINDS = {"figure", "image", "drawing", "graphic", "plot"}
_TABLE_KINDS = {"table", "data"}
_NUMBER_ONLY_ROLES = {"problem", "exercise", "question"}
_BLOCK_TITLES = {
    "theorem": "Theorem",
    "lemma": "Lemma",
    "definition": "Definition",
    "corollary": "Corollary",
    "exercise": "Exercise",
    "question": "Question",
    "problem": "Problem",
    "example": "Example",
    "tryit": "Try It",
}
_SPECIALS = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
# Closing $ must not be an escaped \$. [^$] alone treats that dollar as math.
_MERGED_MATH = re.compile(
    r"(?<!\\)\$((?:\\.|[^$\\])+)\$\s+(?<!\\)\$((?:\\.|[^$\\])+)\$"
)


def escape_latex(text: str) -> str:
    """Map common Unicode math to LaTeX and escape special characters."""
    parts: list[str] = []
    for char in text:
        mapped = _UNICODE.get(char)
        if mapped is not None:
            parts.append(mapped)
        else:
            parts.append(_SPECIALS.get(char, char))
    return _merge_math("".join(parts))


def _join_math(match: re.Match[str]) -> str:
    return f"${match.group(1)} {match.group(2)}$"


def _merge_math(text: str) -> str:
    """Join neighboring math atoms so `$\\pi$ $\\leq$` reads as `$\\pi \\leq$`."""
    previous = None
    while previous != text:
        previous = text
        text = _MERGED_MATH.sub(_join_math, text)
    return text


def render_sheet(
    resolved: list[ResolvedProblem] | ResolvedProblem,
    title: str | None = None,
    parsed: ParseResult | None = None,
    config: object | None = None,
) -> str:
    """Entry used by the command line. ``config`` selects no extra wording."""
    del config
    return render_latex(resolved, title=title, parsed=parsed)


def render_latex(
    resolved: list[ResolvedProblem] | ResolvedProblem,
    title: str | None = None,
    parsed: ParseResult | None = None,
) -> str:
    """Render a complete article. The same input always yields the same bytes."""
    items = [resolved] if isinstance(resolved, ResolvedProblem) else list(resolved)
    if _is_verstraete(items, parsed):
        return _render_verstraete(items, title, parsed)
    return _render_larsen(items, title, parsed)


def _promote(text: str) -> str:
    """Escape text, then turn TeX-able subscripts and hypotheses into math."""
    escaped = escape_latex(text)
    escaped = _HYPOTHESIS.sub(lambda match: rf"$H_{{{match.group(1)}}}\colon$", escaped)
    escaped = _SUBSCRIPT.sub(
        lambda match: f"${match.group(1)}_{{{match.group(2)}}}$",
        escaped,
    )
    return _merge_math(escaped)


def _line_text(line: str) -> str:
    match = _CALLOUT.match(line.strip())
    if match is None:
        return _promote(line)
    kind = match.group(1).capitalize()
    rest = _promote(match.group(2).strip())
    return rf"\noindent\emph{{{kind}:}} {rest}".rstrip()


def _render_larsen(
    items: list[ResolvedProblem],
    title: str | None,
    parsed: ParseResult | None,
) -> str:
    course = parsed.course if parsed and parsed.course else "Course"
    heading = title or (parsed.title if parsed and parsed.title else "Homework")
    due = parsed.due if parsed and parsed.due else "Due date"
    preface, _chapters, _trailers, hints, pending = _sheet_notes(parsed, verstraete=False)
    lines = [
        r"\documentclass[11pt]{article}",
        r"\usepackage[margin=1in]{geometry}",
        r"\usepackage{amsmath,amssymb,amsthm}",
        r"\usepackage{booktabs}",
        r"\usepackage{array}",
        r"\usepackage{enumitem}",
        r"\usepackage{graphicx}",
        "",
        r"\newcommand{\E}{\mathbb{E}}",
        r"\newcommand{\Var}{\operatorname{Var}}",
        r"\newcommand{\bhat}{\hat{\beta}}",
        r"\newcommand{\mutilde}{\tilde{\mu}}",
        r"\newcommand{\tabtitle}[1]{\textit{#1}\\[4pt]}",
        r"\renewcommand{\arraystretch}{1.1}",
        r"\newenvironment{solution}{\par\medskip\noindent\textbf{Solution.}\ }{\par\medskip}",
        "",
        r"\title{" + escape_latex(heading) + r"\\ " + escape_latex(course) + "}",
        r"\author{Your Name}",
        _date_line(due),
        "",
        r"\begin{document}",
        r"\maketitle",
        "",
    ]
    _append_preface(preface, lines)
    number = 1
    for item in items:
        _append_larsen_problem(item, lines, number)
        number += 1
        lines.append("")
    for raw in pending:
        _append_missing(raw, lines, number)
        number += 1
        lines.append("")
    _append_notes(hints, lines)
    lines.append(r"\end{document}")
    lines.append("")
    return "\n".join(lines)


def _render_verstraete(
    items: list[ResolvedProblem],
    title: str | None,
    parsed: ParseResult | None,
) -> str:
    course = parsed.course if parsed and parsed.course else "Course"
    heading = title or (parsed.title if parsed and parsed.title else "Homework")
    due = parsed.due if parsed and parsed.due else ""
    listed, locals_, pulled = _split_cover(items)
    preface, chapters, trailers, hint_blocks, pending = _sheet_notes(parsed, verstraete=True)
    lines = [
        r"\documentclass[11pt]{article}",
        r"\usepackage[margin=1in]{geometry}",
        r"\usepackage{amsmath,amssymb}",
        r"\usepackage{enumitem}",
    ]
    if _needs_tables(listed + locals_ + pulled):
        lines.extend(
            [
                r"\usepackage{booktabs}",
                r"\usepackage{array}",
                r"\newcommand{\tabtitle}[1]{\textit{#1}\\[4pt]}",
            ]
        )
    if _needs_graphics(listed + locals_ + pulled):
        lines.append(r"\usepackage{graphicx}")
    lines.extend(
        [
            "",
            r"\setlength{\parindent}{0pt}",
            r"\setlength{\parskip}{0.5em}",
        ]
    )
    if pulled or listed:
        lines.extend(["", r"\newcommand{\sol}{\par\medskip\noindent\textbf{Solution.} }"])
    lines.extend(["", r"\begin{document}", ""])
    lines.append(r"\begin{center}")
    lines.append(r"  {\large\bfseries " + _course_line(course) + r"}\\[0.3em]")
    lines.append(r"  {\Large\bfseries " + _homework_banner(heading, due) + "}")
    lines.append(r"\end{center}")
    lines.append("")
    _append_preface(preface, lines)
    if chapters:
        lines.extend(_format_chapter_note(line) for line in chapters)
    elif listed:
        lines.extend(_chapter_lines(listed))
    if listed or chapters:
        if trailers:
            lines.append(_promote(trailers[0]))
        elif locals_:
            lines.append(_local_trailer([item.ref.local_id or "" for item in locals_]))
        lines.append("")
    begun = False
    for item in locals_:
        begun = _separate(lines, begun)
        _append_cover_local(item, lines)
        lines.append("")
    # The cover names chapter questions. Each resolved one is still printed.
    for item in listed:
        begun = _separate(lines, begun)
        _append_pulled(item, lines)
        lines.append("")
    inlined = _inlined_keys(locals_)
    for item in pulled:
        if _already_inlined(item, inlined):
            continue
        begun = _separate(lines, begun)
        _append_pulled(item, lines)
        lines.append("")
    for raw in pending:
        lines.append(r"\noindent Problem not found: " + _promote(raw) + ".")
        lines.append("")
    _append_notes(hint_blocks, lines)
    if lines[-1] != "":
        lines.append("")
    lines.append(r"\end{document}")
    lines.append("")
    return "\n".join(lines)


def _date_line(due: str) -> str:
    text = due.strip() or "Due date"
    if not text.lower().startswith("due"):
        text = f"Due {text}"
    return r"\date{" + escape_latex(text) + "}"


def _course_line(course: str) -> str:
    text = escape_latex(course.strip() or "Course")
    return re.sub(r"Prof\.\s*", lambda _match: "Prof.\\ ", text)


def _homework_banner(title: str, due: str) -> str:
    match = re.search(r"(\d+)", title or "")
    if match:
        left = rf"Homework \#{match.group(1)}"
    else:
        left = escape_latex(title or "Homework")
    due_text = due.strip()
    if due_text and not due_text.lower().startswith("due"):
        due_text = f"Due {due_text}"
    if due_text:
        return left + ", " + escape_latex(due_text)
    return left


def _separate(lines: list[str], begun: bool) -> bool:
    """A rule between problems. The first problem on the sheet has none above it."""
    if begun:
        lines.append(r"\hrule")
        lines.append("")
    return True


def _append_preface(preface: list[str], lines: list[str]) -> None:
    if not preface:
        return
    flat: list[str] = []
    for line in preface:
        flat.extend(part.strip() for part in line.splitlines() if part.strip())
    preface = flat
    for index, line in enumerate(preface):
        text = _promote(line)
        if index == 0:
            text = r"\noindent " + text
        if index < len(preface) - 1:
            text += r"\\"
        lines.append(text)
    lines.append("")


_CHAPTER_LINE = re.compile(r"^Chapter\s+(\d+)\s*#\s*(.*)$", re.I)
_TRAILER = re.compile(r"^and\s+problems?\b", re.I)
_HINT_HEADER = re.compile(
    r"^(?:[*∗]+\s*)?(?:notes|hints?(?:\s*/\s*clarifications?)?|clarifications?)\s*:?\s*$",
    re.I,
)
_PAGE_HEADER = re.compile(
    r"^(?:"
    r"\d{2,4}\s+Chapter\s+\d+\b.*"
    r"|Section\s+\d+(?:\.\d+)+\s+\S.*\s\d{2,4}"
    r")$"
)
_BOOK_POINTER_NOTE = re.compile(r"\s+\b(?:from|in)\s+the\s+(?:book|textbook)\b", re.I)


def _sheet_notes(
    parsed: ParseResult | None,
    verstraete: bool,
) -> tuple[list[str], list[str], list[str], list[str], list[str]]:
    """Split sheet notes into preface, chapter lines, trailers, hints, and real misses."""
    preface: list[str] = []
    chapters: list[str] = []
    trailers: list[str] = []
    hints: list[str] = []
    pending: list[str] = []
    seen: set[str] = set()

    def take(raw: str, from_notes: bool) -> None:
        text = raw.strip()
        if not text or text in seen:
            return
        seen.add(text)
        first = text.split("\n", 1)[0].strip()
        if _PREFACE.match(first):
            preface.append(text)
        elif _CHAPTER_LINE.match(first):
            chapters.append(first)
        elif _TRAILER.match(first):
            trailers.append(first)
        elif from_notes or _HINT_HEADER.match(first) or _NOTE_ITEM.match(first):
            hints.append(text)
        else:
            pending.append(text)

    if parsed is not None:
        for block in getattr(parsed, "notes", ()) or ():
            take(block, True)
        for raw in parsed.unresolved:
            take(" ".join(raw.split()), False)
    return preface, chapters, trailers, hints, pending


def _format_chapter_note(line: str) -> str:
    match = _CHAPTER_LINE.match(line.strip())
    if match is None:
        return _promote(line)
    shown: list[str] = []
    for piece in match.group(2).split(","):
        piece = piece.strip().rstrip(".")
        if not piece:
            continue
        starred = "*" in piece or "∗" in piece
        cleaned = piece.replace("*", "").replace("∗", "").strip()
        label = escape_latex(cleaned)
        if starred:
            label += r"$^*$"
        shown.append(label)
    return rf"\textbf{{Chapter {match.group(1)} \#}} " + ", ".join(shown) + r"\\"


def _is_verstraete(items: list[ResolvedProblem], parsed: ParseResult | None) -> bool:
    """A 154 cover lists chapter questions. A solved sheet still prints each problem."""
    if any((item.ref.local_id or "").startswith("H-") for item in items):
        return True
    course = parsed.course if parsed and parsed.course else ""
    if re.search(r"\b154\b", course):
        return True
    for block in getattr(parsed, "notes", ()) or ():
        if _CHAPTER_LINE.match(block.split("\n", 1)[0].strip()):
            return True
    return False


def _split_cover(
    items: list[ResolvedProblem],
) -> tuple[list[ResolvedProblem], list[ResolvedProblem], list[ResolvedProblem]]:
    listed: list[ResolvedProblem] = []
    locals_: list[ResolvedProblem] = []
    pulled: list[ResolvedProblem] = []
    seen_local = False
    for item in items:
        if (item.ref.local_id or "").startswith("H-"):
            seen_local = True
            locals_.append(item)
        elif not seen_local and _is_chapter_question(item):
            listed.append(item)
        else:
            pulled.append(item)
    return listed, locals_, pulled


def _inlined_keys(items: list[ResolvedProblem]) -> set[tuple[str, tuple[str, ...]]]:
    """Book objects already printed inside a local problem."""
    keys: set[tuple[str, tuple[str, ...]]] = set()
    for item in items:
        if item.status != "local":
            continue
        for attachment in item.attachments:
            if _is_missing(attachment) or not attachment.numbers:
                continue
            keys.add(((attachment.kind or "").lower(), tuple(attachment.numbers)))
    return keys


def _already_inlined(item: ResolvedProblem, keys: set[tuple[str, tuple[str, ...]]]) -> bool:
    ref = item.ref
    numbers: list[str] = []
    if ref.chapter is not None:
        numbers.append(str(ref.chapter))
    if ref.section is not None:
        numbers.append(str(ref.section))
    if ref.number is not None:
        numbers.append(str(ref.number))
    if not numbers:
        return False
    return (ref.role, tuple(numbers)) in keys


def _local_has_inlined_statement(item: ResolvedProblem) -> bool:
    for attachment in item.attachments:
        if _is_missing(attachment):
            continue
        kind = (attachment.kind or "").lower()
        if kind not in _INLINED_KINDS:
            continue
        if (attachment.text or "").strip() or attachment.bbox or attachment.image_path:
            return True
    return False


_INLINED_KINDS = {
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
}


def _is_chapter_question(item: ResolvedProblem) -> bool:
    ref = item.ref
    return (
        ref.local_id is None
        and ref.chapter is not None
        and ref.section is None
        and ref.number is not None
    )


def _chapter_lines(items: list[ResolvedProblem]) -> list[str]:
    groups: list[tuple[int, list[ResolvedProblem]]] = []
    index: dict[int, int] = {}
    for item in items:
        chapter = item.ref.chapter if item.ref.chapter is not None else 0
        if chapter not in index:
            index[chapter] = len(groups)
            groups.append((chapter, []))
        groups[index[chapter]][1].append(item)
    lines: list[str] = []
    for chapter, group in groups:
        labels = ", ".join(_list_label(item.ref) for item in group)
        lines.append(rf"\textbf{{Chapter {chapter} \#}} {labels}\\")
    return lines


def _list_label(ref: object) -> str:
    core = _number_core(ref)
    parts = tuple(getattr(ref, "parts", ()) or ())
    if parts:
        core += "(" + ",".join(parts) + ")"
    raw = str(getattr(ref, "raw", "") or "")
    if "*" in raw or "∗" in raw:
        core += r"$^*$"
    return core


def _local_trailer(idents: list[str]) -> str:
    names = [ident for ident in idents if ident]
    if len(names) == 1:
        return f"and Problem {names[0]} below."
    numbers: list[int] = []
    for name in names:
        match = re.fullmatch(r"H-(\d+)", name)
        if match is None:
            numbers = []
            break
        numbers.append(int(match.group(1)))
    if numbers and numbers == list(range(numbers[0], numbers[-1] + 1)):
        return f"and Problems {names[0]} through {names[-1]} below."
    if len(names) == 2:
        return f"and Problems {names[0]} and {names[1]} below."
    return "and Problems " + ", ".join(names[:-1]) + f", and {names[-1]} below."


def _append_cover_local(item: ResolvedProblem, lines: list[str]) -> None:
    ident = item.ref.local_id or "H"
    prose, _givens = _partition_body(item.local_body or "")
    split = _split_subparts(prose) if prose.strip() else None
    intro = prose
    parts: list[tuple[str, str]] = []
    if split is not None:
        intro, parts = split
    intro_lines = _render_prose_or_grid(intro) if intro.strip() else []
    lines.append(r"\medskip")
    if intro_lines:
        lines.append(rf"\textbf{{Problem {ident}.}} {intro_lines[0]}")
        lines.extend(intro_lines[1:])
    else:
        lines.append(rf"\textbf{{Problem {ident}.}}")
    if parts:
        lines.append(r"\begin{enumerate}[label=(\alph*), leftmargin=*]")
        for label, part in parts:
            lines.extend(_prefix_first(r"  \item[(" + label + ")] ", _prose_lines(part, wrap=True)))
        lines.append(r"\end{enumerate}")
    _append_attachments(item, lines)
    # The cited question is part of this problem. A blank solution is written
    # only when that statement and the data it names are both on the sheet.
    gap = missing_statement(item.local_body or "", item.attachments)
    if gap:
        lines.append(r"\noindent\textbf{Incomplete:} " + escape_latex(gap) + ".")
        return
    if _chain_incomplete(item):
        return
    if _local_has_inlined_statement(item):
        lines.append("")
        lines.append(r"\sol")


def _append_pulled(item: ResolvedProblem, lines: list[str]) -> None:
    title = f"{_role_word(item.ref)} {_number_core(item.ref)}".strip()
    lines.append(r"\bigskip")
    lines.append(r"\noindent\textbf{" + escape_latex(title) + ".}")
    if item.status == "unresolved":
        lines.append(r"\noindent Problem not found.")
    else:
        body = _problem_body(item)
        prose, givens = _partition_body(problem_prose(body))
        if prose.strip():
            lines.extend(_render_body(prose, style="larsen"))
        _append_attachments(item, lines)
        if givens:
            lines.extend(_render_givens(givens))
        _finish_problem(item, lines, body, verstraete=True)
        return
    lines.append("")
    lines.append(r"\sol")


def _append_notes(notes: list[str], lines: list[str]) -> None:
    notes = [_BOOK_POINTER_NOTE.sub("", block).strip() for block in notes]
    notes = [block for block in notes if block]
    entries = _hint_entries(notes)
    if not entries:
        return
    lines.append(r"\bigskip")
    lines.append(r"$^*\textbf{Notes:}")
    lines.append("")
    lines.append(r"\begin{description}[leftmargin=1.5em, style=nextline]")
    for label, body in entries:
        if not label:
            lines.extend(_prefix_first(r"  \item[] ", _prose_lines(body, wrap=True)))
            lines.append("")
            continue
        split = _split_subparts(body) if body else None
        if split is not None and not split[0].strip():
            lines.append(rf"  \item[{label}:]")
            lines.append(r"  \begin{itemize}[leftmargin=*]")
            for part_label, part in split[1]:
                lines.extend(
                    _prefix_first(r"    \item[(" + part_label + ")] ", _prose_lines(part, wrap=True))
                )
            lines.append(r"  \end{itemize}")
        elif split is not None:
            lines.extend(_prefix_first(rf"  \item[{label}:] ", _prose_lines(split[0], wrap=True)))
            lines.append(r"  \begin{itemize}[leftmargin=*]")
            for part_label, part in split[1]:
                lines.extend(
                    _prefix_first(r"    \item[(" + part_label + ")] ", _prose_lines(part, wrap=True))
                )
            lines.append(r"  \end{itemize}")
        else:
            lines.extend(_prefix_first(rf"  \item[{label}:] ", _prose_lines(body, wrap=True)))
        lines.append("")
    lines.append(r"\end{description}")


def _hint_entries(blocks: list[str]) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    for block in blocks:
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        if lines and _HINT_HEADER.match(lines[0]):
            lines = lines[1:]
        label: str | None = None
        buffer: list[str] = []

        def flush() -> None:
            nonlocal label, buffer
            if label is not None:
                entries.append((label, "\n".join(buffer).strip()))
            label = None
            buffer = []

        for line in lines:
            match = _NOTE_ITEM.match(line)
            if match:
                flush()
                label = match.group(1)
                if match.group(2).strip():
                    buffer.append(match.group(2).strip())
            elif label is None:
                if entries and entries[-1][0] == "":
                    previous = entries[-1][1]
                    entries[-1] = ("", f"{previous}\n{line}")
                else:
                    entries.append(("", line))
            else:
                buffer.append(line)
        flush()
    return entries


def _append_larsen_problem(item: ResolvedProblem, lines: list[str], number: int) -> None:
    lines.append("%--------------------------------------------------")
    lines.append(f"% SOURCE: {_source(item)}")
    if item.ref.parts:
        requested = ", ".join(f"({part})" for part in item.ref.parts)
        lines.append(f"% Parts requested: {requested}")
    body = ""
    if item.status == "unresolved":
        lines.append(f"% UNRESOLVED: {escape_latex(item.ref.raw)}")
        if item.near:
            near = ", ".join(
                f"{obj.role} {'.'.join(obj.numbers)} PDF p. {obj.page}" for obj in item.near
            )
            lines.append(f"% NEAR: {escape_latex(near)}")
    else:
        body = _problem_body(item)
        if _needs_todo(item, body):
            lines.append("% TODO: check against figure")
    lines.append(r"\section*{" + _larsen_heading(item, number) + "}")
    if item.status == "unresolved":
        lines.append(r"\noindent Problem not found.")
    else:
        prose, givens = _partition_body(problem_prose(body))
        if prose.strip():
            lines.extend(_render_body(prose, style="larsen"))
        _append_attachments(item, lines)
        if givens:
            lines.extend(_render_givens(givens))
        _finish_problem(item, lines, body, verstraete=False)
        return
    lines.append("")
    lines.append(r"\begin{solution}")
    lines.append("")
    lines.append(r"\end{solution}")


def _append_missing(raw: str, lines: list[str], number: int) -> None:
    label = escape_latex(raw.strip() or "unresolved")
    lines.append("%--------------------------------------------------")
    lines.append(f"% UNRESOLVED: {label}")
    lines.append(r"\section*{" + escape_latex(f"Problem {number} ({raw.strip() or 'unresolved'})") + "}")
    lines.append(r"\noindent Problem not found.")
    lines.append("")
    lines.append(r"\begin{solution}")
    lines.append("")
    lines.append(r"\end{solution}")


def _larsen_heading(item: ResolvedProblem, number: int) -> str:
    return f"Problem {number} ({_cite_label(item)})"


def _cite_label(item: ResolvedProblem) -> str:
    ref = item.ref
    core = _number_core(ref)
    if not core:
        core = escape_latex(ref.raw)
    book = _book_label(ref.raw)
    head = f"{book} {core}".strip() if book else core
    if ref.parts:
        head += ", parts " + _parts_phrase(ref.parts)
    return head


def _book_label(raw: str) -> str:
    match = _BOOK_PAGE.match(raw.strip())
    if match is None:
        return ""
    book = " ".join(match.group(1).split())
    if not book or book.split()[0].lower() in _SKIP_BOOK:
        return ""
    return escape_latex(book)


def _number_core(ref: object) -> str:
    if getattr(ref, "role", "") == "local" and getattr(ref, "local_id", None):
        return str(ref.local_id)
    if (
        getattr(ref, "role", "") == "conceptual"
        and getattr(ref, "section", None) is None
        and getattr(ref, "number", None) is not None
    ):
        number = str(ref.number)
    else:
        bits: list[str] = []
        if getattr(ref, "chapter", None) is not None:
            bits.append(str(ref.chapter))
        if getattr(ref, "section", None) is not None:
            bits.append(str(ref.section))
        if getattr(ref, "number", None) is not None:
            bits.append(str(ref.number))
        number = ".".join(bits)
    variant = str(getattr(ref, "variant", "") or "").strip()
    role = str(getattr(ref, "role", "") or "")
    if number and role in _NUMBER_ONLY_ROLES and not variant:
        return number
    if number:
        return f"{_role_label(ref)} {number}".strip()
    return ""


def _parts_phrase(parts: tuple[str, ...]) -> str:
    shown = [f"({part})" for part in parts]
    if len(shown) == 1:
        return shown[0]
    if len(shown) == 2:
        return f"{shown[0]} and {shown[1]}"
    return ", ".join(shown[:-1]) + f", and {shown[-1]}"


def _role_word(ref: object) -> str:
    role = str(getattr(ref, "role", "") or "problem")
    if role == "question":
        return "Question"
    if role == "example":
        return "Example"
    if role == "exercise":
        return "Exercise"
    return "Problem"


def _needs_todo(item: ResolvedProblem, body: str) -> bool:
    if item.low_confidence:
        return True
    if "\ufffd" in body or "???" in body:
        return True
    return any(
        "\ufffd" in (attachment.text or "") or "???" in (attachment.text or "")
        for attachment in item.attachments
    )


def _partition_body(text: str) -> tuple[str, list[str]]:
    kept: list[str] = []
    givens: list[str] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if _GIVEN.match(line):
            givens.append(line.strip())
        else:
            kept.append(line)
    return "\n".join(kept), givens


def _render_givens(lines_in: list[str]) -> list[str]:
    equations: list[str] = []
    for line in lines_in:
        match = _GIVEN.match(line)
        if match is None:
            continue
        body = match.group(1).strip().rstrip(".")
        for piece in _split_csv(body):
            if "=" not in piece:
                continue
            left, right = piece.split("=", 1)
            equations.append(f"{_align_side(left)} &= {_align_side(right)}")
    if not equations:
        return []
    rows = ["", r"\begin{align*}"]
    for index in range(0, len(equations), 2):
        chunk = equations[index : index + 2]
        shown = []
        for offset, equation in enumerate(chunk):
            last = index + offset == len(equations) - 1
            shown.append(equation if last else equation + ",")
        rows.append(" & ".join(shown) + r" \\")
    rows.append(r"\end{align*}")
    return rows


def _align_side(text: str) -> str:
    return _promote(text.strip()).replace("$", "")


def _split_csv(text: str) -> list[str]:
    pieces: list[str] = []
    current: list[str] = []
    depth = 0
    for char in text:
        if char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        if char == "," and depth == 0:
            pieces.append("".join(current).strip())
            current = []
            continue
        current.append(char)
    tail = "".join(current).strip()
    if tail:
        pieces.append(tail)
    return pieces


def _problem_body(item: ResolvedProblem) -> str:
    """Book statement, then a sheet note that is not already in that statement."""
    if item.status == "local":
        return item.local_body or ""
    book = item.match.text if item.match else ""
    extra = (item.local_body or "").strip()
    if not extra:
        return book
    if not book.strip():
        return extra
    return f"{book.rstrip()}\n{extra}"


def _render_body(text: str, style: str = "larsen") -> list[str]:
    split = _split_subparts(text)
    if split is None:
        return _render_prose_or_grid(text)
    intro, parts = split
    rows: list[str] = []
    if intro.strip():
        rows.extend(_render_prose_or_grid(intro))
        rows.append("")
    if style == "cover":
        rows.append(r"\begin{enumerate}[label=(\alph*), leftmargin=*]")
        indent = "  "
    else:
        rows.append(r"\begin{enumerate}")
        indent = ""
    for label, part in parts:
        rows.extend(_prefix_first(indent + r"\item[(" + label + ")] ", _render_prose_or_grid(part)))
    rows.append(r"\end{enumerate}")
    return rows


def _render_prose_or_grid(text: str) -> list[str]:
    """Prose stays prose. A run of pipe rows becomes a booktabs table."""
    text = _lift_diagram_labels(text)
    rendered: list[str] = []
    prose: list[str] = []
    grid: list[str] = []

    def flush_prose() -> None:
        if prose:
            rendered.extend(_prose_lines("\n".join(prose), wrap=True))
            prose.clear()

    def flush_grid() -> None:
        if len(grid) >= 2:
            rows = [_line_cells(line) for line in grid]
            width = max((len(row) for row in rows), default=0)
            full = sum(len(row) == width for row in rows)
            if width >= 2 and full >= 2:
                padded = [row + [""] * (width - len(row)) for row in rows]
                rendered.extend(_booktabs("", padded))
                grid.clear()
                return
        prose.extend(grid)
        grid.clear()

    sketch: list[str] = []

    def flush_sketch() -> None:
        if len(sketch) >= 4:
            flush_prose()
            rendered.append(r"\begin{verbatim}")
            rendered.extend(sketch)
            rendered.append(r"\end{verbatim}")
        else:
            prose.extend(sketch)
        sketch.clear()

    for line in text.replace("\r\n", "\n").split("\n"):
        stripped = line.strip()
        if stripped and _PAGE_HEADER.match(stripped):
            continue
        if " | " in line:
            flush_sketch()
            flush_prose()
            grid.append(stripped)
        elif _is_sketch_line(stripped):
            flush_grid()
            flush_prose()
            sketch.append(stripped)
        else:
            flush_sketch()
            flush_grid()
            if stripped:
                prose.append(line)
    flush_sketch()
    flush_grid()
    flush_prose()
    return rendered


def _is_sketch_line(line: str) -> bool:
    """A graph drawn as one label per line. Not a part marker and not a sentence."""
    if not line or _part_match(line) or _PAGE_HEADER.match(line):
        return False
    if len(line) > 24:
        return False
    words = line.replace(",", " ").split()
    if len(words) > 6:
        return False
    if "," not in line and len(line.split()) > 3:
        return False
    return True


def _lift_diagram_labels(text: str) -> str:
    """Pull node labels out of a sentence. A label list that is already alone stays."""
    lines = text.replace("\r\n", "\n").split("\n")
    short = [line.strip() for line in lines if _is_sketch_line(line.strip())]
    prose = [line for line in lines if line.strip() and not _is_sketch_line(line.strip())]
    nodes = [line for line in short if len(line.split()) <= 2]
    if len(nodes) < 6 or not prose:
        return text
    return "\n".join([*prose, *short])


def _prefix_first(prefix: str, prose: list[str]) -> list[str]:
    if not prose:
        return [prefix.rstrip()]
    head, *tail = prose
    return [prefix + head, *tail]


def _split_subparts(text: str) -> tuple[str, list[tuple[str, str]]] | None:
    """Turn textbook (a)/(b) markers into list items. Leave short asides alone."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lined = _split_part_lines(normalized)
    if lined is not None and not _parts_still_inline(lined):
        return lined
    matches = list(_INLINE_PART.finditer(normalized))
    if len(matches) < 2:
        return None
    pieces = []
    letters = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(normalized)
        pieces.append(normalized[match.end() : end].strip())
        letters.append(match.group(1).lower())
    if all(len(piece) < 12 for piece in pieces):
        return None
    intro = normalized[: matches[0].start()].strip()
    return intro, list(zip(letters, pieces, strict=True))


def _parts_still_inline(split: tuple[str, list[tuple[str, str]]]) -> bool:
    """A part body can still hide (b) on the same line. An aside in the intro stays prose."""
    _intro, parts = split
    used = {label for label, _body in parts}
    blob = "\n".join(part for _label, part in parts)
    return any(match.group(1).lower() not in used for match in _INLINE_PART.finditer(blob))


def _split_part_lines(text: str) -> tuple[str, list[tuple[str, str]]] | None:
    intro: list[str] = []
    items: list[tuple[str, str]] = []
    label: str | None = None
    buffer: list[str] = []
    found = False
    for line in text.split("\n"):
        matched = _part_match(line)
        if matched is None:
            if label is None:
                intro.append(line)
            elif line.strip():
                buffer.append(line.strip())
            continue
        found = True
        new_label, rest = matched
        # "your solution in" / "(b) may" is the same part, not a second (b).
        if label is not None and (
            new_label == label or any(new_label == existing for existing, _body in items)
        ):
            buffer.append(line.strip())
            continue
        if label is None:
            intro.extend(buffer)
        else:
            items.append((label, " ".join(buffer).strip()))
        label = new_label
        buffer = [rest.strip()] if rest.strip() else []
    if label is not None:
        items.append((label, " ".join(buffer).strip()))
    if not found:
        return None
    return "\n".join(intro).strip(), items


def _part_match(line: str) -> tuple[str, str] | None:
    grouped = _LINE_GROUP.match(line)
    if grouped:
        return f"{grouped.group(1).lower()}--{grouped.group(2).lower()}", grouped.group(3)
    listed = _LINE_LIST.match(line)
    if listed:
        letters = [part.strip().lower() for part in listed.group(1).split(",")]
        label = f"{letters[0]}--{letters[-1]}" if _contiguous(letters) else ",".join(letters)
        return label, listed.group(2)
    match = _LINE_PART.match(line)
    if match:
        return match.group(1).lower(), match.group(2)
    return None


def _contiguous(letters: list[str]) -> bool:
    if len(letters) < 2 or any(len(letter) != 1 for letter in letters):
        return False
    codes = [ord(letter) for letter in letters]
    return codes == list(range(codes[0], codes[0] + len(codes)))


def _prose_lines(text: str, wrap: bool) -> list[str]:
    lines: list[str] = []
    joined: list[str] = []
    for line in text.strip("\n").split("\n"):
        piece = line.strip()
        if joined and joined[-1].endswith("-") and piece[:1].islower():
            joined[-1] = joined[-1][:-1] + piece
        else:
            joined.append(line)
    for line in joined:
        if not line.strip():
            lines.append("")
            continue
        rendered = _line_text(line.strip())
        lines.extend(_wrap_lines(rendered) if wrap else [rendered])
    while lines and lines[-1] == "":
        lines.pop()
    return lines


def _wrap_lines(text: str, width: int = 160) -> list[str]:
    if len(text) <= width:
        return [text]
    words = text.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        if not current or len(current) + 1 + len(word) <= width:
            current = word if not current else f"{current} {word}"
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _append_attachments(item: ResolvedProblem, lines: list[str]) -> None:
    visible = [
        attachment
        for attachment in item.attachments
        if (attachment.kind or "").lower() != "region"
    ]
    figures = [attachment for attachment in visible if _is_figure(attachment)]
    figure_ids = {id(attachment) for attachment in figures}
    others = [attachment for attachment in visible if id(attachment) not in figure_ids]
    for attachment in figures:
        lines.extend(_render_figure(attachment))
    for attachment in others:
        lines.extend(_render_block(attachment))


def _needs_tables(items: list[ResolvedProblem]) -> bool:
    if any(" | " in _problem_body(item) for item in items):
        return True
    return any(
        (attachment.kind or "").lower() in _TABLE_KINDS and (attachment.text or "").strip()
        for item in items
        for attachment in item.attachments
    )


def _needs_graphics(items: list[ResolvedProblem]) -> bool:
    return any(_is_figure(attachment) and attachment.image_path for item in items for attachment in item.attachments)


def _is_figure(attachment: Attachment) -> bool:
    kind = (attachment.kind or "").lower()
    if kind in _FIGURE_KINDS:
        return True
    return kind in _TABLE_KINDS and not (attachment.text or "").strip()


def _render_figure(attachment: Attachment) -> list[str]:
    image = _image_path(attachment)
    raw = attachment.text or ""
    rows, prose = _partition_rows(raw)
    prose_flat = " ".join(prose.split())
    # No crop: scatter rows are a table. A caption sentence is not a picture.
    if not image:
        if rows:
            caption = _figure_caption(attachment, prose_flat) if prose_flat else _figure_label(attachment).rstrip(".")
            return _booktabs(caption, rows)
        caption = _figure_caption(attachment, " ".join(raw.split()))
        label = _figure_label(attachment).rstrip(".")
        if not caption or caption.rstrip(".").lower() == label.lower():
            return []
        return ["", *_prose_lines(caption, wrap=True)]
    lines = ["", r"\begin{center}"]
    lines.append(rf"\includegraphics[width=\linewidth]{{{image}}}")
    caption_source = prose_flat if rows else " ".join(raw.split())
    caption = _figure_caption(attachment, caption_source)
    if caption:
        lines.append("")
        lines.append(r"{\small " + _promote(caption) + "}")
    lines.append(r"\end{center}")
    return lines


def _figure_caption(attachment: Attachment, text: str) -> str:
    label = _figure_label(attachment)
    flat = " ".join(text.split())
    if not label:
        sentence = re.split(r"(?<=[.!?])\s+", flat, maxsplit=1)[0].strip() if flat else ""
        return sentence if sentence and len(sentence) <= 140 else ""
    if not flat or _PAGE_HEADER.match(flat):
        return label
    label_key = label.rstrip(".").lower()
    if flat.lower().startswith(label_key):
        flat = flat[len(label_key) :].lstrip(" .:")
    sentence = re.split(r"(?<=[.!?])\s+", flat, maxsplit=1)[0].strip()
    if not sentence or len(sentence) > 140:
        return label
    if sentence.lower().startswith(label_key):
        return sentence if len(sentence) <= 160 else label
    shown = label if label.endswith(".") else label + "."
    return f"{shown} {sentence}".strip()


def _figure_label(attachment: Attachment) -> str:
    kind = (attachment.kind or "").lower()
    if kind == "region":
        return "Crop of this problem."
    if kind == "table" and not attachment.numbers and not attachment.name:
        return ""
    if kind in {"drawing", "image", "graphic", "plot"} and not attachment.numbers and not attachment.name:
        return ""
    numbers = ".".join(attachment.numbers)
    if numbers:
        return f"Figure {numbers}."
    if attachment.name:
        return f"Figure {attachment.name}."
    return "Figure."


def _finish_problem(
    item: ResolvedProblem,
    lines: list[str],
    body: str,
    *,
    verstraete: bool,
) -> None:
    """Blank solution only when the statement and the data it names are both here.

    A matched label is not enough. A label doubled, a label plus a token, or a
    named sample, table, figure, matching, boundary, or ``marked token-...``
    with nothing attached stays incomplete and does not get a Solution line.
    """
    gap = missing_statement(body, item.attachments)
    if gap:
        lines.append(r"\noindent\textbf{Incomplete:} " + escape_latex(gap) + ".")
        return
    if _chain_incomplete(item):
        return
    if verstraete:
        lines.append("")
        lines.append(r"\sol")
        return
    lines.append("")
    lines.append(r"\begin{solution}")
    lines.append("")
    lines.append(r"\end{solution}")


def _chain_incomplete(item: ResolvedProblem) -> bool:
    """A cited definition or exercise that is not in the index leaves the sheet open."""
    return any(_is_missing(attachment) for attachment in item.attachments)


def _is_missing(attachment: Attachment) -> bool:
    return bool(getattr(attachment, "missing", False)) or (attachment.kind or "").lower() == "missing"


def _render_block(attachment: Attachment) -> list[str]:
    kind = (attachment.kind or "note").lower()
    if _is_missing(attachment):
        label = (attachment.name or "").strip() or _block_heading(attachment)
        return ["", r"\noindent " + escape_latex(f"{label} is missing.")]
    if kind in _TABLE_KINDS:
        return _render_table(attachment)
    text = attachment.text or ""
    image = _image_path(attachment)
    if not text.strip() and not image:
        return []
    if text.strip():
        heading_plain = _block_heading(attachment)
        body = _without_leading_label(heading_plain, text)
        if kind in {"question", "exercise", "problem", "example", "conceptual"}:
            body = problem_prose(body)
        if kind in {"question", "exercise", "problem", "conceptual"} and body.strip():
            heading = escape_latex(heading_plain)
            rows = _render_body(body, style="larsen")
            if kind == "definition":
                return ["", r"\noindent\textbf{" + heading + ".}", "", *rows]
            return ["", *_prefix_first(r"\noindent\textit{" + heading + r".} ", rows)]
        prose = _prose_lines(body, wrap=True) if body.strip() else []
        heading = escape_latex(heading_plain)
        if not prose:
            if kind in {"theorem", "lemma", "corollary"}:
                return []
            return ["", r"\noindent\textit{" + heading + "."]
        if kind == "definition":
            return ["", r"\noindent\textbf{" + heading + ".}", "", *prose]
        return ["", *_prefix_first(r"\noindent\textit{" + heading + r".} ", prose)]
    return ["", rf"\noindent\includegraphics[width=\linewidth]{{{image}}}"]


def _render_table(attachment: Attachment) -> list[str]:
    """Booktabs for extracted cells. A crop is only for a table that has no cells."""
    text = attachment.text or ""
    if not text.strip():
        if _image_path(attachment):
            return _render_figure(attachment)
        return []
    rows, caption = _partition_rows(text)
    title = _join_title(_table_title(attachment), caption if rows else "")
    if rows is None:
        lines = ["", r"\begin{center}"]
        if title:
            lines.append(r"\tabtitle{" + escape_latex(title) + "}")
        lines.extend(_prose_lines(text, wrap=True))
        lines.append(r"\end{center}")
        return lines
    return _booktabs(title, rows)


def _booktabs(title: str, rows: list[list[str]]) -> list[str]:
    """Caption command, then a real booktabs table. The command is not escaped."""
    lines = ["", r"\begin{center}"]
    shown = " ".join(title.split()).strip()
    if shown:
        lines.append(r"\tabtitle{" + escape_latex(shown) + "}")
    lines.append(r"\begin{tabular}{" + _colspec(rows) + "}")
    lines.append(r"\toprule")
    lines.append(_table_row(rows[0]))
    if len(rows) > 1:
        lines.append(r"\midrule")
        for row in rows[1:]:
            lines.append(_table_row(row))
    lines.append(r"\bottomrule")
    lines.append(r"\end{tabular}")
    lines.append(r"\end{center}")
    return lines


def _join_title(title: str, caption: str) -> str:
    caption = " ".join(caption.split()).strip()
    title = " ".join(title.split()).strip()
    # Leftover section prose is not a caption. Keep the short table name.
    if len(caption) > 90:
        caption = ""
    if not caption:
        return title
    if not title or caption.lower().startswith(title.lower().rstrip(".")):
        return caption
    if title.endswith("."):
        return f"{title} {caption}"
    return f"{title}. {caption}"


def _without_leading_label(heading: str, text: str) -> str:
    """Drop a label the heading already prints, so the body does not repeat it."""
    prefix = heading.strip().rstrip(".")
    if not prefix:
        return text
    updated = re.sub(rf"^\s*{re.escape(prefix)}\s*\.?\s*", "", text, count=1, flags=re.I)
    words = re.findall(r"[A-Za-z]{4,}", updated)
    if not updated.strip() or len(words) < 2:
        return ""
    return updated


def _colspec(rows: list[list[str]]) -> str:
    width = len(rows[0])
    spec: list[str] = []
    for column in range(width):
        longest = max(len(row[column]) if column < len(row) else 0 for row in rows)
        spec.append("l" if column == 0 and longest > 18 else "c")
    return "".join(spec)


def _table_row(cells: list[str]) -> str:
    return " & ".join(_promote(cell) for cell in cells) + r"\\"


def _table_rows(text: str) -> list[list[str]] | None:
    """Cell rows. A prose caption that is wider than the grid stays out of the cells."""
    rows, _caption = _partition_rows(text)
    return rows


def _partition_rows(text: str) -> tuple[list[list[str]] | None, str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    raw_lines = [line.strip() for line in normalized.split("\n") if line.strip()]
    if len(raw_lines) < 2:
        return None, ""
    parsed = [(line, _line_cells(line)) for line in raw_lines]
    widths = [len(cells) for _, cells in parsed if len(cells) >= 2]
    if not widths:
        return None, ""
    counts: dict[int, int] = {}
    for width in widths:
        counts[width] = counts.get(width, 0) + 1
    width = max(counts, key=lambda item: (counts[item], -item))
    if counts[width] < 2:
        return None, ""
    rows: list[list[str]] = []
    caption: list[str] = []
    seen_grid = False
    for line, cells in parsed:
        if len(cells) == width and all(len(cell) <= 60 for cell in cells):
            seen_grid = True
            rows.append(cells)
            continue
        tokens = line.split()
        # "Tree Grams" has no pipe, but it is the header of the grid under it.
        if (
            not seen_grid
            and len(tokens) == width
            and 2 <= len(tokens) <= 6
            and len(line) <= 40
            and not re.search(r"[.!?]", line)
            and all(len(token) <= 16 for token in tokens)
        ):
            rows.append(tokens)
            continue
        caption.append(line)
    if len(rows) < 2:
        return None, ""
    return rows, " ".join(caption)


def _line_cells(line: str) -> list[str]:
    if "|" in line:
        return [cell.strip() for cell in line.strip().strip("|").split("|")]
    if "\t" in line:
        return [cell.strip() for cell in line.split("\t")]
    if re.search(r" {2,}", line):
        return [cell.strip() for cell in re.split(r" {2,}", line) if cell.strip()]
    parts = line.split()
    if (
        2 <= len(parts) <= 6
        and len(line) <= 60
        and any(re.search(r"\d", part) for part in parts)
        and all(len(part) <= 24 for part in parts)
    ):
        return parts
    return [line]


def _table_title(attachment: Attachment) -> str:
    numbers = ".".join(attachment.numbers)
    name = (attachment.name or "").strip()
    if name and len(name) <= 80:
        return name
    if numbers:
        return f"Table {numbers}"
    return "Data table"


def _block_heading(attachment: Attachment) -> str:
    kind = (attachment.kind or "note").lower()
    base = _BLOCK_TITLES.get(kind, kind[:1].upper() + kind[1:] if kind else "Note")
    numbers = ".".join(attachment.numbers)
    if numbers:
        base = f"{base} {numbers}"
    name = (attachment.name or "").strip()
    if name and name not in base and len(name) <= 80:
        base = f"{base} ({name})"
    return base


def _image_path(attachment: Attachment) -> str:
    if not attachment.image_path:
        return ""
    return attachment.image_path.replace("\\", "/")


def _role_label(ref: object) -> str:
    role = str(getattr(ref, "role", "") or "problem")
    variant = str(getattr(ref, "variant", "") or "").strip()
    if role == "example":
        return "Example"
    if role == "tryit":
        return "Try It"
    if role == "conceptual":
        return "Conceptual exercise"
    if variant and role == "exercise":
        return f"{variant} exercise"
    if variant:
        return f"{variant} problem"
    return "Problem"


def _source(item: ResolvedProblem) -> str:
    ref = item.ref
    if item.match is None:
        if item.status == "local" and ref.local_id:
            return f"Homework sheet, Problem {ref.local_id}"
        return ref.raw
    page = item.match.printed_page or item.match.page
    bits = [f"Textbook p. {page}"]
    if ref.chapter is not None and ref.section is not None:
        bits.append(f"Section {ref.chapter}.{ref.section}")
    elif ref.section is not None:
        bits.append(f"Section {ref.section}")
    elif ref.chapter is not None:
        bits.append(f"Chapter {ref.chapter}")
    leaf = ref.number if ref.number is not None else ".".join(item.match.numbers)
    bits.append(f"{_role_label(ref)} {leaf}".strip())
    return ", ".join(bits)

