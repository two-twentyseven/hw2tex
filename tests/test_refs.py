"""Table-driven tests for homework citation shapes."""

from __future__ import annotations

from pathlib import Path

import pytest

from hw2tex.extract import read_pdf
from hw2tex.refs import parse_refs

ROOT = Path(__file__).resolve().parents[1]


def _sig(ref) -> tuple:
    return (
        ref.chapter,
        ref.section,
        ref.number,
        ref.role,
        ref.parts,
        ref.page,
        ref.local_id,
        ref.variant,
    )


@pytest.mark.parametrize(
    ("text", "expected", "unresolved"),
    [
        (
            "Larsen and Marx page 488, question 10.2.7. Do (a) and (b) only.",
            [(10, 2, 7, "question", ("a", "b"), 488, None, None)],
            0,
        ),
        (
            "Also page 555-556 for one question.",
            [(None, None, None, "question", (), (555, 556), None, None)],
            0,
        ),
        (
            "page 555-556, question 8.2.4",
            [(8, 2, 4, "question", (), (555, 556), None, None)],
            0,
        ),
        (
            "Relevant sections in textbook by Larsen and Marx: 6.2, 6.3, 6.4.",
            [],
            0,
        ),
        (
            "Chapter 6# 6.1, 6.6(a,b), 6.8(a), 6.18*.",
            [
                (6, None, 1, "question", (), None, None, None),
                (6, None, 6, "question", ("a", "b"), None, None, None),
                (6, None, 8, "question", ("a",), None, None, None),
                (6, None, 18, "question", (), None, None, None),
            ],
            0,
        ),
        (
            "Problems H-701 through H-704",
            [
                (None, None, None, "local", (), None, "H-701", None),
                (None, None, None, "local", (), None, "H-702", None),
                (None, None, None, "local", (), None, "H-703", None),
                (None, None, None, "local", (), None, "H-704", None),
            ],
            0,
        ),
        (
            "Problem H-401",
            [(None, None, None, "local", (), None, "H-401", None)],
            0,
        ),
        (
            "(Ch. 4 conceptual exercise 7)",
            [(4, None, 7, "conceptual", (), None, None, None)],
            0,
        ),
        (
            "Conceptual exercise 3",
            [(None, None, 3, "conceptual", (), None, None, None)],
            0,
        ),
        (
            "9.1.1",
            [(9, 1, 1, "problem", (), None, None, None)],
            0,
        ),
        (
            "question 9.1.1",
            [(9, 1, 1, "question", (), None, None, None)],
            0,
        ),
        (
            "Exercise 9.1.1",
            [(9, 1, 1, "exercise", (), None, None, None)],
            0,
        ),
        (
            "Example 9.1.1",
            [(9, 1, 1, "example", (), None, None, None)],
            0,
        ),
        (
            "Try It 9.1.1",
            [(9, 1, 1, "tryit", (), None, None, None)],
            0,
        ),
        (
            "Review Exercise 9.1.1",
            [(9, 1, 1, "exercise", (), None, None, "Review")],
            0,
        ),
        (
            "Section Exercise 9.1.1",
            [(9, 1, 1, "exercise", (), None, None, "Section")],
            0,
        ),
        (
            "Section 3.2: 5, 7, 12-15",
            [
                (3, 2, number, "exercise", (), None, None, None)
                for number in (5, 7, 12, 13, 14, 15)
            ],
            0,
        ),
        (
            "Chapter 2, problems 1, 3, 5-9",
            [
                (2, None, number, "problem", (), None, None, None)
                for number in (1, 3, 5, 6, 7, 8, 9)
            ],
            0,
        ),
        (
            "pp. 120-121, #4, #6",
            [
                (None, None, 4, "problem", (), (120, 121), None, None),
                (None, None, 6, "problem", (), (120, 121), None, None),
            ],
            0,
        ),
        (
            "Ch. 5 #12",
            [(5, None, 12, "problem", (), None, None, None)],
            0,
        ),
        (
            "odd problems in 3.1, 1-21",
            [
                (3, 1, number, "problem", (), None, None, None)
                for number in range(1, 22, 2)
            ],
            0,
        ),
        (
            "Problem 3.2.5",
            [(3, 2, 5, "problem", (), None, None, None)],
            0,
        ),
        (
            "Exercise 4.17",
            [(4, None, 17, "exercise", (), None, None, None)],
            0,
        ),
    ],
)
def test_citation_shapes(text: str, expected: list[tuple], unresolved: int) -> None:
    parsed = parse_refs(text)
    assert [_sig(ref) for ref in parsed.refs] == expected
    assert len(parsed.unresolved) == unresolved


def test_relevant_sections_do_not_swallow_a_real_citation() -> None:
    text = "\n".join(
        [
            "Larsen and Marx page 488, question 10.2.7. Do (a) and (b) only.",
            "Relevant sections in textbook by Larsen and Marx: 6.2, 6.3, 6.4.",
        ]
    )
    parsed = parse_refs(text)
    assert len(parsed.refs) == 1
    assert parsed.refs[0].number == 7
    assert parsed.refs[0].parts == ("a", "b")
    assert parsed.unresolved == []


def test_nested_book_ref_inside_a_local_problem() -> None:
    text = "\n".join(
        [
            "Problems H-701 through H-704.",
            "Problem H-701.",
            "Do Question 3.3(a,b,c,d) from the book.",
            "Explain the matching in words.",
            "Problem H-401.",
            "Compute two plus two and box the integer.",
        ]
    )
    parsed = parse_refs(text)
    locals_ = [ref.local_id for ref in parsed.refs if ref.role == "local"]
    assert locals_ == ["H-701", "H-702", "H-703", "H-704", "H-401"]
    nested = [ref for ref in parsed.refs if ref.role == "question"]
    assert len(nested) == 1
    assert _sig(nested[0])[:4] == (3, None, 3, "question")
    assert nested[0].parts == ("a", "b", "c", "d")
    assert "Explain the matching" in parsed.local_bodies["H-701"]
    assert "two plus two" in parsed.local_bodies["H-401"]
    assert parsed.unresolved == []


def test_problem_with_a_written_body_stays_local() -> None:
    text = "Problem 2.\nShow that every even integer is divisible by two."
    parsed = parse_refs(text)
    assert len(parsed.refs) == 1
    assert parsed.refs[0].role == "local"
    assert parsed.refs[0].local_id == "2"
    assert "divisible by two" in parsed.local_bodies["2"]
    assert parsed.unresolved == []


def test_bad_input_is_unresolved_not_dropped() -> None:
    lines = [
        "Question ???",
        "Section banana: 5, 7",
        "Do the problems on page xyz",
        "Exercise 9.1.",
    ]
    parsed = parse_refs("\n".join(lines))
    assert parsed.refs == []
    assert parsed.unresolved == lines


def test_conceptual_pair_is_not_section_4_7() -> None:
    parsed = parse_refs("(Ch. 4 conceptual exercise 7)\nConceptual exercise 3")
    assert len(parsed.refs) == 2
    assert parsed.refs[0].section is None
    assert (parsed.refs[0].chapter, parsed.refs[0].number) == (4, 7)
    assert parsed.refs[1].section is None
    assert (parsed.refs[1].chapter, parsed.refs[1].number) == (4, 3)


def test_reader_feeds_the_larsen_sheet(fixtures: dict[str, Path]) -> None:
    document = read_pdf(fixtures["larsen"])
    assert document.pages[0].number == 1
    assert "Larsen and Marx" in document.text
    parsed = parse_refs(document.text)
    assert any(ref.number == 7 and ref.role == "question" for ref in parsed.refs)
    assert not any(ref.section == 2 and ref.chapter == 6 for ref in parsed.refs)
    assert parsed.unresolved == []
