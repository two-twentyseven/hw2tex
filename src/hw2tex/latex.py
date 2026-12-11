"""Deterministic Overleaf LaTeX for resolved homework problems."""

from __future__ import annotations

import re

from hw2tex.models import Attachment, ParseResult, ResolvedProblem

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
_INLINE_PART = re.compile(r"(?<![\w])\(([a-z])\)\s+", re.I)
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


def render_latex(
    resolved: list[ResolvedProblem] | ResolvedProblem,
    title: str | None = None,
    parsed: ParseResult | None = None,
) -> str:
    """Render a complete article. The same input always yields the same bytes."""
    items = [resolved] if isinstance(resolved, ResolvedProblem) else list(resolved)
    course = parsed.course if parsed and parsed.course else "Course"
    heading = title or (parsed.title if parsed and parsed.title else "Homework")
    due = parsed.due if parsed and parsed.due else "Due date"
    lines = [
        r"\documentclass[11pt]{article}",
        r"\usepackage[margin=1in]{geometry}",
        r"\usepackage{amsmath,amssymb}",
        r"\usepackage{booktabs}",
        r"\usepackage{array}",
        r"\usepackage{graphicx}",
        "",
        r"\newcommand{\sol}{\medskip\noindent\textbf{Solution.} }",
        r"\newcommand{\tabtitle}[1]{\textit{#1}\\[4pt]}",
        r"\renewcommand{\arraystretch}{1.1}",
        "",
        r"\title{" + escape_latex(heading) + r"\\ " + escape_latex(course) + "}",
        r"\author{Your Name}",
        _date_line(due),
        "",
        r"\begin{document}",
        r"\maketitle",
        "",
    ]
    number = 1
    for item in items:
        _append_problem(item, lines, number)
        number += 1
        lines.append("")
    if parsed is not None:
        for raw in parsed.unresolved:
            _append_missing(raw, lines, number)
            number += 1
            lines.append("")
    lines.append(r"\end{document}")
    lines.append("")
    return "\n".join(lines)


def _date_line(due: str) -> str:
    text = due.strip() or "Due date"
    if not text.lower().startswith("due"):
        text = f"Due {text}"
    return r"\date{" + escape_latex(text) + "}"


def _append_problem(item: ResolvedProblem, lines: list[str], number: int) -> None:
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
        body = item.local_body if item.status == "local" else (item.match.text if item.match else "")
        if _needs_todo(item, body):
            lines.append("% TODO: check against figure")
    lines.append(rf"\section*{{{escape_latex(_section_heading(item, number))}}}")
    if item.status == "unresolved":
        lines.append(r"\noindent Problem not found.")
    else:
        if body.strip():
            lines.extend(_render_body(body))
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
    lines.append("")
    lines.append(r"\sol")


def _append_missing(raw: str, lines: list[str], number: int) -> None:
    """Keep a citation that never became a problem ref on the sheet."""
    label = escape_latex(raw.strip() or "unresolved")
    lines.append("%--------------------------------------------------")
    lines.append(f"% UNRESOLVED: {label}")
    lines.append(rf"\section*{{{escape_latex(f'Problem {number} ({raw.strip() or "unresolved"})')}}}")
    lines.append(r"\noindent Problem not found.")
    lines.append("")
    lines.append(r"\sol")


def _needs_todo(item: ResolvedProblem, body: str) -> bool:
    if item.low_confidence:
        return True
    if "\ufffd" in body or "???" in body:
        return True
    return any(
        "\ufffd" in (attachment.text or "") or "???" in (attachment.text or "")
        for attachment in item.attachments
    )


def _render_body(text: str) -> list[str]:
    split = _split_subparts(text)
    if split is None:
        return _prose_lines(text, wrap=True)
    intro, parts = split
    rows: list[str] = []
    if intro.strip():
        rows.extend(_prose_lines(intro, wrap=True))
    for letter, part in parts:
        if rows:
            rows.append("")
        rows.extend(_prefix_first(f"({letter}) ", _prose_lines(part, wrap=True)))
    return rows


def _prefix_first(prefix: str, prose: list[str]) -> list[str]:
    if not prose:
        return [prefix]
    head, *tail = prose
    return [prefix + head, *tail]


def _split_subparts(text: str) -> tuple[str, list[tuple[str, str]]] | None:
    """Turn textbook (a)/(b) markers into list items. Leave short asides alone."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lined = _split_part_lines(normalized)
    if lined is not None:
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


def _split_part_lines(text: str) -> tuple[str, list[tuple[str, str]]] | None:
    intro: list[str] = []
    items: list[tuple[str, str]] = []
    letter: str | None = None
    buffer: list[str] = []
    found = False
    for line in text.split("\n"):
        match = _LINE_PART.match(line)
        if match is None:
            if letter is None:
                intro.append(line)
            elif line.strip():
                buffer.append(line.strip())
            continue
        found = True
        if letter is None:
            intro.extend(buffer)
        else:
            items.append((letter, " ".join(buffer).strip()))
        letter = match.group(1).lower()
        buffer = [match.group(2).strip()] if match.group(2).strip() else []
    if letter is not None:
        items.append((letter, " ".join(buffer).strip()))
    if not found:
        return None
    return "\n".join(intro).strip(), items


def _prose_lines(text: str, wrap: bool) -> list[str]:
    escaped = escape_latex(text.strip("\n"))
    if not wrap:
        return escaped.split("\n")
    lines: list[str] = []
    for line in escaped.split("\n"):
        lines.extend(_wrap_lines(line))
    return lines


def _wrap_lines(text: str, width: int = 100) -> list[str]:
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


def _is_figure(attachment: Attachment) -> bool:
    kind = (attachment.kind or "").lower()
    if kind in _FIGURE_KINDS:
        return True
    return kind in _TABLE_KINDS and not (attachment.text or "").strip()


def _render_figure(attachment: Attachment) -> list[str]:
    image = _image_path(attachment)
    text = " ".join((attachment.text or "").split())
    if not image and not text:
        return []
    lines = ["", r"\begin{center}"]
    if image:
        lines.append(rf"\includegraphics[width=\linewidth]{{{image}}}")
    caption = _figure_caption(attachment, text)
    if caption:
        if image:
            lines.append("")
        lines.append(r"{\small " + escape_latex(caption) + "}")
    if text and text not in caption:
        lines.extend(_prose_lines(attachment.text or "", wrap=True))
    lines.append(r"\end{center}")
    return lines


def _figure_caption(attachment: Attachment, text: str) -> str:
    label = _figure_label(attachment)
    if not text:
        return label
    label_key = label.rstrip(".").lower()
    if text.lower().startswith(label_key):
        return text if len(text) <= 160 else label
    if len(label) + 1 + len(text) <= 160:
        return f"{label} {text}"
    return label


def _figure_label(attachment: Attachment) -> str:
    kind = (attachment.kind or "").lower()
    if kind == "region":
        return "Crop of this problem."
    if kind == "table":
        return "Table crop."
    if kind in {"drawing", "image", "graphic", "plot"} and not attachment.numbers:
        return "Figure crop."
    word = "Figure"
    numbers = ".".join(attachment.numbers)
    if numbers:
        return f"{word} {numbers}."
    if attachment.name:
        return f"{word} {attachment.name}."
    return f"{word}."


def _render_block(attachment: Attachment) -> list[str]:
    kind = (attachment.kind or "note").lower()
    if kind in _TABLE_KINDS:
        return _render_table(attachment)
    text = attachment.text or ""
    image = _image_path(attachment)
    if not text.strip() and not image:
        return []
    if text.strip():
        prose = _prose_lines(text, wrap=True)
        heading = escape_latex(_block_heading(attachment))
        lines = ["", *_prefix_first(r"\noindent\textit{" + heading + r".} ", prose)]
        return lines
    return ["", rf"\noindent\includegraphics[width=\linewidth]{{{image}}}"]


def _render_table(attachment: Attachment) -> list[str]:
    """Booktabs when cell text is present. A crop is only for a table image."""
    text = attachment.text or ""
    if not text.strip():
        if _image_path(attachment):
            return _render_figure(attachment)
        return []
    title = escape_latex(_table_title(attachment))
    rows = _table_rows(text)
    lines = ["", r"\begin{center}", r"\tabtitle{" + title + "}"]
    if rows is None:
        lines.extend(_prose_lines(text, wrap=True))
        lines.append(r"\end{center}")
        return lines
    lines.append(r"\begin{tabular}{" + ("c" * len(rows[0])) + "}")
    lines.append(r"\toprule")
    lines.append(_table_row(rows[0]))
    lines.append(r"\midrule")
    for row in rows[1:]:
        lines.append(_table_row(row))
    lines.append(r"\bottomrule")
    lines.append(r"\end{tabular}")
    lines.append(r"\end{center}")
    return lines


def _table_row(cells: list[str]) -> str:
    return " & ".join(escape_latex(cell) for cell in cells) + r"\\"


def _table_rows(text: str) -> list[list[str]] | None:
    """Rows of cells. A prose caption is not a grid and stays out of a tabular."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    lines = [line.strip() for line in normalized.split("\n") if line.strip()]
    if len(lines) < 2:
        return None
    rows: list[list[str]] = []
    for line in lines:
        if "|" in line:
            cells = [cell.strip() for cell in line.strip("|").split("|")]
        elif "\t" in line:
            cells = [cell.strip() for cell in line.split("\t")]
        elif re.search(r" {2,}", line):
            cells = [cell.strip() for cell in re.split(r" {2,}", line) if cell.strip()]
        else:
            cells = line.split()
        if len(cells) < 2:
            return None
        rows.append(cells)
    width = len(rows[0])
    if any(len(row) != width for row in rows):
        return None
    return rows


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


def _section_heading(item: ResolvedProblem, number: int) -> str:
    return f"Problem {number} ({_label(item)})"


def _label(item: ResolvedProblem) -> str:
    ref = item.ref
    if ref.role == "local" and ref.local_id:
        core = ref.local_id
    else:
        if ref.role == "conceptual" and ref.section is None and ref.number is not None:
            number = str(ref.number)
        else:
            bits: list[str] = []
            if ref.chapter is not None:
                bits.append(str(ref.chapter))
            if ref.section is not None:
                bits.append(str(ref.section))
            if ref.number is not None:
                bits.append(str(ref.number))
            number = ".".join(bits)
        variant = (ref.variant or "").strip()
        if number and ref.role in _NUMBER_ONLY_ROLES and not variant:
            core = number
        elif number:
            core = f"{_role_label(ref)} {number}".strip()
        else:
            core = ref.raw
    if ref.parts:
        core = f"{core} ({', '.join(ref.parts)})"
    return core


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
