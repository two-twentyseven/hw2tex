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
_FIGURE_KINDS = {"figure", "image", "drawing", "region", "graphic", "plot"}
_BLOCK_TITLES = {
    "theorem": "Referenced theorem",
    "lemma": "Referenced lemma",
    "definition": "Referenced definition",
    "corollary": "Referenced corollary",
    "table": "Data table",
    "data": "Data table",
    "exercise": "Referenced exercise",
    "question": "Referenced question",
    "problem": "Referenced problem",
    "example": "Referenced example",
    "tryit": "Referenced try it",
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
        r"\documentclass{article}",
        r"\usepackage{amsmath}",
        r"\usepackage{amssymb}",
        r"\usepackage{amsthm}",
        r"\usepackage{enumitem}",
        r"\usepackage{graphicx}",
        r"\usepackage[margin=1in]{geometry}",
        r"\usepackage{fancyhdr}",
        r"% Extracted text is unchecked. Compare odd spots with the figure crop.",
        r"\setlength{\parindent}{0pt}",
        r"\setlength{\parskip}{0.45em}",
        r"\pagestyle{fancy}",
        r"\fancyhf{}",
        r"\fancyhead[L]{" + escape_latex(course) + "}",
        r"\fancyhead[R]{" + escape_latex(heading) + "}",
        r"\fancyfoot[C]{\thepage}",
        r"\renewcommand{\headrulewidth}{0.4pt}",
        r"\setlength{\headheight}{14.5pt}",
        r"\newenvironment{solution}{%",
        r"  \par\medskip",
        r"  \noindent\rule{\linewidth}{0.4pt}\par\nopagebreak",
        r"  \noindent\textbf{Solution}\par\nopagebreak",
        r"  \begin{quote}",
        r"}{%",
        r"  \end{quote}",
        r"  \noindent\rule{\linewidth}{0.4pt}\par",
        r"}",
        r"\begin{document}",
        r"\begin{center}",
        r"{\large " + escape_latex(course) + r"}\\[0.7em]",
        r"{\Large " + escape_latex(heading) + r"}\\[0.55em]",
        r"Due: " + escape_latex(due),
        r"\end{center}",
        r"\noindent Name: \underline{\hspace{4cm}}\hfill ID: \underline{\hspace{4cm}}",
        r"\par\medskip",
        r"\noindent\rule{\linewidth}{0.4pt}",
        "",
    ]
    for item in items:
        _append_problem(item, lines)
        lines.append("")
    if parsed is not None:
        for raw in parsed.unresolved:
            lines.append(r"\section*{Unresolved reference}")
            lines.append(f"% UNRESOLVED: {escape_latex(raw)}")
            lines.append(r"\textbf{[Problem not found]}")
            lines.append("")
            lines.append(r"\begin{solution}")
            lines.append("  % Write your solution here.")
            lines.append(r"\end{solution}")
            lines.append(r"\bigskip")
            lines.append("")
    lines.append(r"\end{document}")
    lines.append("")
    return "\n".join(lines)


def _append_problem(item: ResolvedProblem, lines: list[str]) -> None:
    lines.append(f"% SOURCE: {_source(item)}")
    lines.append(rf"\section*{{{escape_latex(_heading(item))}}}")
    if item.status == "unresolved":
        lines.append(f"% UNRESOLVED: {escape_latex(item.ref.raw)}")
        if item.near:
            near = ", ".join(
                f"{obj.role} {'.'.join(obj.numbers)} PDF p. {obj.page}" for obj in item.near
            )
            lines.append(f"% NEAR: {escape_latex(near)}")
        lines.append(r"\textbf{[Problem not found]}")
    else:
        body = item.local_body if item.status == "local" else (item.match.text if item.match else "")
        if item.ref.parts:
            requested = ", ".join(f"({part})" for part in item.ref.parts)
            lines.append(f"% Parts requested: {requested}")
        if _needs_todo(item, body):
            lines.append("% TODO: check against figure")
        if body.strip():
            lines.extend(_render_body(body))
        figures = [attachment for attachment in item.attachments if _is_figure(attachment)]
        figure_ids = {id(attachment) for attachment in figures}
        others = [attachment for attachment in item.attachments if id(attachment) not in figure_ids]
        for attachment in figures:
            lines.extend(_render_figure(attachment))
        for attachment in others:
            lines.extend(_render_block(attachment))
    lines.append("")
    lines.append(r"\begin{solution}")
    lines.append("  % Write your solution here.")
    lines.append(r"\end{solution}")
    lines.append(r"\bigskip")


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
    rows = [r"\begin{enumerate}[label={(\alph*)}, leftmargin=2.25em, itemsep=0.4em, topsep=0.4em]"]
    for letter, part in parts:
        rows.extend(_prefix_first(r"\item[(" + letter + ")] ", _prose_lines(part, wrap=True)))
    rows.append(r"\end{enumerate}")
    if not intro.strip():
        return rows
    return [*_prose_lines(intro, wrap=True), "", *rows]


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
    return kind == "table" and not (attachment.text or "").strip()


def _render_figure(attachment: Attachment) -> list[str]:
    image = _image_path(attachment)
    text = " ".join((attachment.text or "").split())
    if not image and not text:
        return []
    lines = [""]
    if image:
        lines.append(rf"\noindent\includegraphics[width=\linewidth]{{{image}}}")
        lines.append("")
    caption = _figure_caption(attachment, text)
    lines.append(r"\noindent{\small " + escape_latex(caption) + "}")
    if text and text not in caption:
        lines.extend(escape_latex(attachment.text or "").split("\n"))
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
    text = attachment.text or ""
    image = _image_path(attachment)
    if not text.strip() and not image:
        return []
    lines = [
        "",
        r"\begin{quote}",
        r"\noindent\textbf{" + escape_latex(_block_heading(attachment)) + r"}\par",
    ]
    if image:
        lines.append(rf"\noindent\includegraphics[width=\linewidth]{{{image}}}\par")
    if text.strip():
        lines.extend(_prose_lines(text, wrap=True))
    lines.append(r"\end{quote}")
    return lines


def _block_heading(attachment: Attachment) -> str:
    kind = (attachment.kind or "note").lower()
    base = _BLOCK_TITLES.get(kind, f"Referenced {kind}")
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


def _heading(item: ResolvedProblem) -> str:
    ref = item.ref
    if ref.role == "local" and ref.local_id:
        title = f"Problem {ref.local_id}"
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
            number = ".".join(bits) if bits else ref.raw
        title = f"{_role_label(ref)} {number}".strip()
    if ref.parts:
        title = f"{title} ({', '.join(ref.parts)})"
    return title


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
