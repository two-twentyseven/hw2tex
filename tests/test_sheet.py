"""Preface notes reach the renderer, and attached cells and crops are not dropped."""

from __future__ import annotations

from hw2tex.latex import render_latex
from hw2tex.models import Attachment, IndexedObject, ParseResult, ProblemRef, ResolvedProblem
from hw2tex.refs import parse_refs
from hw2tex.sheet import render_sheet


def test_header_lines_stay_notes() -> None:
    parsed = parse_refs(
        "\n".join(
            [
                "Chapter 6# 6.1, 6.6(a,b), 6.8(a), 6.18*.",
                "Relevant sections in textbook by Larsen and Marx: 6.2, 6.3, 6.4.",
                "Lecture notes: estimation from chapter 11.",
                "Notes: Bring a pencil.",
                "Hints:",
                "Starred items are marked on the chapter line.",
                "Problem H-401.",
                "Do Question 3.3(a,b,c,d) from the book.",
            ]
        )
    )
    assert any(ref.chapter == 6 and ref.number == 18 for ref in parsed.refs)
    assert any(ref.local_id == "H-401" for ref in parsed.refs)
    assert any(ref.role == "question" and ref.number == 3 for ref in parsed.refs)
    blob = "\n".join(parsed.notes)
    assert "6.18*" in blob
    assert "Relevant sections in textbook by Larsen and Marx: 6.2, 6.3, 6.4." in blob
    assert "Lecture notes: estimation from chapter 11." in blob
    assert "Bring a pencil." in blob
    assert "Starred items are marked on the chapter line." in blob
    assert "Relevant sections" not in " ".join(parsed.unresolved)
    assert "Starred items" not in " ".join(parsed.unresolved)


def test_default_sheet_matches_the_renderer_without_notes() -> None:
    item = _problem()
    parsed = ParseResult(refs=[], unresolved=[], course="Synthetic Algebra", title="Homework 2", due="Friday")
    assert render_sheet([item], parsed=parsed) == render_latex([item], parsed=parsed)


def test_larsen_preface_keeps_table_cells_and_figure_crop() -> None:
    figure = Attachment(
        kind="figure",
        text="A named crop.",
        numbers=("1", "2"),
        image_path="figures/crop.png",
    )
    item = _problem(attachments=[_Cells(), figure])  # type: ignore[list-item]
    parsed = ParseResult(
        refs=[],
        unresolved=[],
        course="MATH 181B",
        title="Homework 6",
        due="Friday",
        notes=("Relevant sections in textbook by Larsen and Marx: 6.2, 6.3, 6.4.",),
    )
    tex = render_sheet([item], parsed=parsed)
    assert r"\maketitle" in tex
    assert r"\usepackage{amsmath,amssymb,amsthm}" in tex
    assert r"\usepackage{enumitem}" in tex
    assert r"Problem 1 (11.3.2, parts (a) and (b))" in tex
    assert "Relevant sections in textbook by Larsen and Marx: 6.2, 6.3, 6.4." in tex
    assert r"\begin{tabular}" in tex
    assert "Alder" in tex and "418" in tex
    assert r"\includegraphics" in tex
    assert "figures/crop.png" in tex
    assert "tikzpicture" not in tex
    assert r"\begin{solution}" in tex
    assert r"\end{solution}" in tex
    assert "Write your solution" not in tex


def test_verstraete_header_keeps_chapter_line_and_local_body() -> None:
    local = ResolvedProblem(
        ref=ProblemRef(None, None, None, "local", (), None, "Problem H-401.", "H-401"),
        status="local",
        match=None,
        attachments=[],
        near=[],
        local_body="Do Question 3.3(a,b,c,d) from the book.",
    )
    parsed = ParseResult(
        refs=[],
        unresolved=[],
        course="MATH 154",
        title="Homework 4",
        due="Tuesday",
        notes=(
            "Chapter 5# 5.2*, 5.6(a,b).",
            "Notes: Bring the matching notes.",
            "Hints:\nStarred questions have a hint in the book.",
        ),
    )
    tex = render_sheet([local], parsed=parsed)
    assert r"\maketitle" not in tex
    assert r"\begin{center}" in tex
    assert "Homework" in tex
    assert r"\textbf{Chapter 5 \#}" in tex
    assert r"$^*$" in tex
    assert "and Problem H-401 below." in tex
    assert r"\textbf{Problem H-401.}" in tex
    assert "Do Question 3.3(a,b,c,d) from the book." in tex
    assert r"\begin{description}" in tex
    assert "Starred questions have a hint." in tex
    assert "in the book" not in tex
    assert "tikzpicture" not in tex


class _Cells:
    """Stand-in for a table attachment that carries rows separately from text."""

    kind = "table"
    text = ""
    page = None
    bbox = None
    numbers = ("10", "2")
    name = "Orchard weights"
    image_path = None
    cells = (("Tree", "Grams"), ("Alder", "418"))


def _problem(attachments: list[Attachment] | None = None) -> ResolvedProblem:
    match = IndexedObject(
        role="question",
        numbers=("11", "3", "2"),
        name=None,
        page=12,
        printed_page=657,
        text="Count the sample and stop.",
        bbox=(0.0, 0.0, 10.0, 10.0),
    )
    return ResolvedProblem(
        ref=ProblemRef(11, 3, 2, "question", ("a", "b"), 657, "11.3.2", None),
        status="resolved",
        match=match,
        attachments=list(attachments or []),
        near=[],
        local_body="",
    )
