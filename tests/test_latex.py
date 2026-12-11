"""LaTeX escaping and a deterministic CLI render of both PDFs."""

from __future__ import annotations

from pathlib import Path

from hw2tex.cli import main
from hw2tex.latex import escape_latex, render_latex
from hw2tex.models import Attachment, IndexedObject, ParseResult, ProblemRef, ResolvedProblem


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
    assert r"\documentclass[11pt]{article}" in text
    assert r"\usepackage{amsmath,amssymb,amsthm}" in text
    assert r"\usepackage{booktabs}" in text
    assert r"\usepackage{graphicx}" in text
    assert r"\usepackage{enumitem}" in text
    assert "margin=1in" in text
    assert r"\maketitle" in text
    assert r"\newcommand{\E}{\mathbb{E}}" in text
    assert r"\newcommand{\bhat}{\hat{\beta}}" in text
    assert r"\newenvironment{solution}{\par\medskip\noindent\textbf{Solution.}\ }{\par\medskip}" in text
    assert r"\begin{solution}" in text
    assert sentences.QUESTION_911 in text
    assert sentences.EXAMPLE_911 in text
    assert sentences.EXAMPLE_912 not in text
    assert "Problem not found." in text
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
    assert r"\section*{Problem 1 (9.1.2)}" in text
    assert "Problem not found." in text
    assert r"\begin{solution}" in text
    assert r"\sol" not in text


def test_overleaf_sheet_matches_golden_layout() -> None:
    """The hand-edited sheet stays byte-stable: title, crops, callouts, solution."""
    first = _layout_document()
    second = _layout_document()
    assert first == second
    golden = Path(__file__).parent.joinpath("golden", "main.tex").read_text(encoding="utf-8")
    assert first == golden
    assert r"\title{Homework 2\\ Synthetic Algebra}" in first
    assert r"\author{Your Name}" in first
    assert r"\date{Due Friday}" in first
    assert r"\maketitle" in first
    assert r"\noindent Relevant sections in textbook: 3.2, 9.9.\\" in first
    assert r"Relevant lecture notes: Lecture 1." in first
    assert r"\section*{Problem 1 (3.2.5, p.\ 123, parts (a) and (b))}" in first
    assert r"\section*{Problem 2 (9.9.4)}" in first
    assert r"\section*{Problem 3 (Section banana: 5)}" in first
    assert r"\section*{Relevant" not in first
    assert r"\includegraphics[width=\linewidth]{figures/p3-2-5.png}" in first
    assert "figures/table-4-2.png" not in first
    assert r"\multicolumn{2}{c}{\textbf{Table 4.2}}" in first
    assert r"\begin{tabular}{cc}" in first
    assert r"\toprule" in first
    assert r"\midrule" in first
    assert r"\bottomrule" in first
    assert r"\begin{enumerate}" in first
    assert r"\item[(a)] Use the first bound carefully." in first
    assert r"\item[(b)] Use the second bound." in first
    assert r"\noindent\emph{Note:}" in first
    assert r"\begin{align*}" in first
    assert r"n &= 4" in first
    assert "Theorem 2.1 (Mean)" in first
    assert r"\begin{solution}" in first
    assert r"\newenvironment{solution}{\par\medskip\noindent\textbf{Solution.}\ }{\par\medskip}" in first
    assert "% TODO: check against figure" in first
    assert "% SOURCE: Textbook p. 123, Section 3.2, Problem 5" in first
    assert "NEAR_TEXT_MUST_NOT_APPEAR" not in first
    assert "Do (a) and (b) only" in first
    assert "Problem not found." in first
    assert first.split(r"\section*{Problem 1")[1].split(r"\section*{Problem 2")[0].count("Problem not found.") == 0


def _layout_document() -> str:
    match = IndexedObject(
        role="exercise",
        numbers=("3", "2", "5"),
        name=None,
        page=12,
        printed_page=123,
        text=(
            "Compute 100% of a_b where π ≤ 2.\n"
            "Do (a) and (b) only.\n"
            "Note: synthetic bound note.\n\n"
            "(a) Use the first bound carefully.\n"
            "(b) Use the second bound.\n"
            "Given: n = 4, s = 1."
        ),
        bbox=(0.0, 0.0, 10.0, 10.0),
    )
    problem = ResolvedProblem(
        ref=ProblemRef(3, 2, 5, "exercise", ("a", "b"), 123, "Section 3.2: 5", None),
        status="resolved",
        match=match,
        attachments=[
            Attachment(
                kind="figure",
                text="A scatter of points named early in the book.",
                numbers=("1", "21"),
                image_path="figures/p3-2-5.png",
            ),
            Attachment(
                kind="theorem",
                text="SUMTOKEN closed form for the first integers.",
                numbers=("2", "1"),
                name="Mean",
            ),
            Attachment(
                kind="table",
                text="Ada 1\nBea 2",
                numbers=("4", "2"),
                image_path="figures/table-4-2.png",
            ),
        ],
        near=[],
        local_body="",
        low_confidence=True,
    )
    missing = ResolvedProblem(
        ref=ProblemRef(9, 9, 4, "problem", (), None, "Section 9.9: 4", None),
        status="unresolved",
        match=None,
        attachments=[],
        near=[
            IndexedObject(
                role="example",
                numbers=("9", "9", "4"),
                name=None,
                page=4,
                printed_page=4,
                text="NEAR_TEXT_MUST_NOT_APPEAR",
                bbox=(0.0, 0.0, 1.0, 1.0),
            )
        ],
        local_body="",
    )
    parsed = ParseResult(
        refs=[],
        unresolved=[
            "Relevant sections in textbook: 3.2, 9.9.",
            "Relevant lecture notes: Lecture 1.",
            "Section banana: 5",
        ],
        course="Synthetic Algebra",
        title="Homework 2",
        due="Friday",
    )
    return render_latex([problem, missing], parsed=parsed)


def test_verstraete_cover_matches_golden_layout() -> None:
    """A 154 cover lists chapter questions, prints each question, and records real notes."""
    first = _verstraete_document()
    second = _verstraete_document()
    assert first == second
    golden = Path(__file__).parent.joinpath("golden", "verstraete.tex").read_text(encoding="utf-8")
    assert first == golden
    assert r"\setlength{\parindent}{0pt}" in first
    assert r"\setlength{\parskip}{0.5em}" in first
    assert r"\begin{center}" in first
    assert r"{\large\bfseries Math 154, Fall 2026, Prof.\ Ada}\\[0.3em]" in first
    assert r"{\Large\bfseries Homework \#4, Due Friday October 23, 2026}" in first
    assert r"\maketitle" not in first
    assert r"\textbf{Chapter 3 \#} 3.1, 3.4$^*$, 3.8\\" in first
    assert "and Problem H-401 below." in first
    assert r"\textbf{Problem H-401.}" in first
    assert r"\begin{enumerate}[label=(\alph*), leftmargin=*]" in first
    assert r"\item[(a--d)] Do Question 3.3(a,b,c,d) from the book." in first
    assert "local sheet sentence" in first
    assert first.count("listed-question-body") == 3
    assert r"\noindent\textbf{Question 3.1.}" in first
    assert r"\noindent\textbf{Question 3.4.}" in first
    assert r"\noindent\textbf{Question 3.8.}" in first
    assert r"\noindent\textbf{Question 3.3.}" in first
    assert "pulled-question-body" in first
    local, questions = first.split(r"\textbf{Problem H-401.}", 1)[1].split(
        r"\noindent\textbf{Question", 1
    )
    assert r"\sol" not in local
    assert r"\begin{solution}" not in local
    assert r"\sol" in questions
    assert "listed-question-body" in questions
    assert r"$^*\textbf{Notes:}" in first
    assert r"\begin{description}[leftmargin=1.5em, style=nextline]" in first
    assert r"\item[3.4:]" in first
    assert "Keep the sheet hint beside the starred number." in first
    assert r"\begin{itemize}[leftmargin=*]" in first
    assert r"\item[(a)] Use the walk length that was written on the sheet." in first
    assert "Problem not found." not in first


def _verstraete_document() -> str:
    def question(number: int, raw: str, body: str) -> ResolvedProblem:
        return ResolvedProblem(
            ref=ProblemRef(3, None, number, "question", (), None, raw, None),
            status="resolved",
            match=IndexedObject(
                role="question",
                numbers=("3", str(number)),
                name=None,
                page=1,
                printed_page=1,
                text=body,
                bbox=(0.0, 0.0, 1.0, 1.0),
            ),
            attachments=[],
            near=[],
            local_body="",
        )

    listed = [
        question(1, "3.1", "listed-question-body"),
        question(4, "3.4*", "listed-question-body"),
        question(8, "3.8", "listed-question-body"),
    ]
    local = ResolvedProblem(
        ref=ProblemRef(None, None, None, "local", (), None, "Problem H-401.", "H-401"),
        status="local",
        match=None,
        attachments=[],
        near=[],
        local_body=(
            "All parts of this problem are a local sheet sentence.\n"
            "(a-d) Do Question 3.3(a,b,c,d) from the book.\n"
            "(e) Name the center."
        ),
    )
    pulled = ResolvedProblem(
        ref=ProblemRef(3, None, 3, "question", ("a", "b", "c", "d"), None, "Question 3.3(a,b,c,d)", None),
        status="resolved",
        match=IndexedObject(
            role="question",
            numbers=("3", "3"),
            name=None,
            page=2,
            printed_page=2,
            text="pulled-question-body",
            bbox=(0.0, 0.0, 1.0, 1.0),
        ),
        attachments=[],
        near=[],
        local_body="",
    )
    parsed = ParseResult(
        refs=[],
        unresolved=[
            "3.4: Keep the sheet hint beside the starred number.",
            "3.3: (a) Use the walk length that was written on the sheet.",
        ],
        course="Math 154, Fall 2026, Prof. Ada",
        title="Homework 4",
        due="Friday October 23, 2026",
    )
    return render_latex([*listed, local, pulled], parsed=parsed)
