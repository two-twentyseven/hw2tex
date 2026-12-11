"""LaTeX escaping and a deterministic CLI render of both PDFs."""

from __future__ import annotations

from pathlib import Path

from hw2tex.cli import main
from hw2tex.latex import escape_latex, render_latex
from hw2tex.models import ProblemRef, ResolvedProblem


def test_escape_specials_and_unicode() -> None:
    assert escape_latex(r"100% & #_$_") == r"100\% \& \#\_\$\_"
    assert escape_latex("a^b~c {x}") == r"a\textasciicircum{}b\textasciitilde{}c \{x\}"
    escaped = escape_latex("π ≤ 2 × α")
    assert r"\pi" in escaped
    assert r"\leq" in escaped
    assert r"\times" in escaped
    assert r"\alpha" in escaped
    assert r"\textbackslash{}" in escape_latex("a\\b")


def test_cli_reads_both_pdfs_and_is_deterministic(fixtures, sentences, tmp_path: Path) -> None:
    first = tmp_path / "a"
    second = tmp_path / "b"
    args = [str(fixtures["bare"]), str(fixtures["textbook"]), "-o"]
    assert main([*args, str(first)]) == 0
    assert main([*args, str(second)]) == 0
    left = (first / "main.tex").read_bytes()
    right = (second / "main.tex").read_bytes()
    assert left == right
    text = left.decode("utf-8")
    assert r"\documentclass{article}" in text
    assert r"\usepackage{amsmath}" in text
    assert r"\usepackage{amssymb}" in text
    assert r"\usepackage{graphicx}" in text
    assert "margin=1in" in text
    assert r"\begin{solution}" in text
    assert sentences.QUESTION_911 in text
    assert sentences.EXAMPLE_911 in text
    assert sentences.EXAMPLE_912 not in text
    assert r"\textbf{[Problem not found]}" in text
    assert "% UNRESOLVED:" in text
    assert any(path.suffix == ".png" and path.stat().st_size > 200 for path in first.rglob("*.png"))


def test_figures_sheet_crops_a_named_figure(fixtures, sentences, tmp_path: Path) -> None:
    out = tmp_path / "fig"
    assert main([str(fixtures["figures"]), str(fixtures["textbook"]), "-o", str(out)]) == 0
    text = (out / "main.tex").read_text(encoding="utf-8")
    assert sentences.THEOREM_21 in text
    assert sentences.THEOREM_210 not in text
    assert sentences.FIGURE_121 in text
    assert "classroom seating" not in text
    assert r"\includegraphics" in text
    assert any(path.suffix == ".png" for path in (out / "figures").glob("*.png"))


def test_unresolved_placeholder_without_a_pdf() -> None:
    ref = ProblemRef(9, 1, 2, "problem", (), None, "9.1.2", None)
    item = ResolvedProblem(ref, "unresolved", None, [], [], "")
    text = render_latex([item])
    assert "% UNRESOLVED: 9.1.2" in text
    assert r"\textbf{[Problem not found]}" in text
