"""Deterministic Overleaf LaTeX for resolved homework problems."""

from __future__ import annotations

import re

from hw2tex.models import Attachment, ParseResult, ResolvedProblem

_UNICODE = {
    "−": "-",
    "–": "--",
    "—": "---",
    "×": r"\times",
    "·": r"\cdot",
    "≤": r"\leq",
    "≥": r"\geq",
    "≠": r"\neq",
    "≈": r"\approx",
    "∑": r"\sum",
    "∫": r"\int",
    "π": r"\pi",
    "√": r"\sqrt{}",
    "∞": r"\infty",
    "α": r"\alpha",
    "β": r"\beta",
    "γ": r"\gamma",
    "δ": r"\delta",
    "θ": r"\theta",
    "λ": r"\lambda",
    "μ": r"\mu",
    "σ": r"\sigma",
    "φ": r"\phi",
    "ω": r"\omega",
    "Δ": r"\Delta",
    "Σ": r"\Sigma",
    "Ω": r"\Omega",
    "“": "``",
    "”": "''",
    "‘": "`",
    "’": "'",
}


def escape_latex(text: str) -> str:
    """Map common Unicode math to LaTeX, then escape special characters."""
    protected: list[str] = []

    def protect(command: str) -> str:
        protected.append(command)
        return f"\x00{len(protected) - 1}\x00"

    pieces: list[str] = []
    for char in text:
        mapped = _UNICODE.get(char)
        pieces.append(protect(mapped) if mapped is not None else char)
    raw = "".join(pieces)
    raw = raw.replace("\\", protect(r"\textbackslash{}"))
    mapping = {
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
    raw = "".join(mapping.get(char, char) for char in raw)

    def restore(match: re.Match[str]) -> str:
        return protected[int(match.group(1))]

    return re.sub(r"\x00(\d+)\x00", restore, raw)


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
    blocks = [
        r"\documentclass{article}",
        r"\usepackage{amsmath}",
        r"\usepackage{amssymb}",
        r"\usepackage{amsthm}",
        r"\usepackage{enumitem}",
        r"\usepackage{graphicx}",
        r"\usepackage[margin=1in]{geometry}",
        r"\usepackage{fancyhdr}",
        r"\pagestyle{fancy}",
        r"\fancyhf{}",
        r"\fancyhead[R]{Homework}",
        r"\fancyfoot[C]{\thepage}",
        r"\newenvironment{solution}{%",
        r"  \par\medskip\noindent\textbf{Solution.}\par\smallskip",
        r"  \begin{quote}",
        r"}{%",
        r"  \end{quote}",
        r"  \medskip",
        r"}",
        r"\begin{document}",
        r"\begin{center}",
        r"{\Large " + escape_latex(course) + r"}\\[0.5em]",
        r"{\large " + escape_latex(heading) + r"}\\[0.5em]",
        r"Due: " + escape_latex(due) + r"\\[0.5em]",
        r"Name: \underline{\hspace{4cm}} \quad ID: \underline{\hspace{4cm}}",
        r"\end{center}",
        "",
    ]
    for item in items:
        blocks.append(_render_item(item))
        blocks.append("")
    if parsed is not None:
        for raw in parsed.unresolved:
            blocks.append(f"% UNRESOLVED: {escape_latex(raw)}")
            blocks.append(r"\textbf{[Problem not found]}")
            blocks.append("")
    blocks.append(r"\end{document}")
    blocks.append("")
    return "\n".join(blocks)


def _render_item(item: ResolvedProblem) -> str:
    lines = [f"% SOURCE: {_source(item)}", rf"\section*{{{escape_latex(_heading(item))}}}"]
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
        if item.low_confidence:
            lines.append("% TODO: check against figure")
        if body:
            lines.append(escape_latex(body))
        for attachment in item.attachments:
            lines.extend(_render_attachment(attachment))
    lines.extend(
        [
            "",
            r"\begin{solution}",
            "  % Write your solution here.",
            r"\end{solution}",
            r"\bigskip",
        ]
    )
    return "\n".join(lines)


def _render_attachment(attachment: Attachment) -> list[str]:
    lines: list[str] = []
    if attachment.text:
        label = attachment.kind.capitalize()
        if attachment.numbers:
            label = f"{label} {'.'.join(attachment.numbers)}"
        elif attachment.name:
            label = attachment.name
        lines.append("")
        lines.append(r"\noindent\textbf{" + escape_latex(label) + "}")
        lines.append(escape_latex(attachment.text))
    if attachment.image_path:
        path = attachment.image_path.replace("\\", "/")
        lines.append(rf"\includegraphics[width=\linewidth]{{{path}}}")
    return lines


def _heading(item: ResolvedProblem) -> str:
    ref = item.ref
    if ref.role == "local" and ref.local_id:
        return f"Problem {ref.local_id}"
    bits: list[str] = []
    if ref.chapter is not None:
        bits.append(str(ref.chapter))
    if ref.section is not None:
        bits.append(str(ref.section))
    if ref.number is not None:
        bits.append(str(ref.number))
    number = ".".join(bits) if bits else ref.raw
    title = f"{ref.role.capitalize()} {number}".strip()
    if ref.variant:
        title = f"{ref.variant} {title}"
    if ref.parts:
        title = f"{title} ({','.join(ref.parts)})"
    return title


def _source(item: ResolvedProblem) -> str:
    if item.match is None:
        return item.ref.raw
    obj = item.match
    printed = obj.printed_page
    return f"Textbook PDF p. {obj.page}, printed p. {printed}, {obj.role} {'.'.join(obj.numbers)}"
