"""Stress ladder for ambiguous labels, attachments, and scanned PDFs.

Synthetic pages come from scripts/make_stress_fixtures.py. Real textbooks are
not used. Assertions stay on the ladder even when a call has to be pointed at
the public parser, index, resolve, and LaTeX functions.
"""

from __future__ import annotations

import re
import signal
import sys
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import make_stress_fixtures as fixtures  # noqa: E402

ODD_NUMBERS = [1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21]
EVEN_NUMBERS = [2, 4, 6, 8, 10, 12, 14, 16, 18, 20]


@pytest.fixture(scope="session")
def stress_paths() -> dict[str, Path]:
    return fixtures.generate(fixtures.STRESS_DIR)


@pytest.fixture(scope="session")
def book_index(stress_paths: dict[str, Path]) -> Any:
    return index_textbook(stress_paths["textbook"])


def test_fixture_pdfs_contain_the_ladder_text(stress_paths: dict[str, Path]) -> None:
    """The fake book and homework sheet actually carry the ladder's sentences."""
    pymupdf = pytest.importorskip("pymupdf")
    book = pymupdf.open(stress_paths["textbook"])
    book_text = _plain(" ".join(page.get_text("text") for page in book))
    question_page = figure_page = None
    for index, page in enumerate(book):
        page_text = page.get_text("text")
        if "Exercise 7.4.3" in page_text:
            question_page = index
        if "Figure 7.8" in page_text and "Table 7.9" in page_text:
            figure_page = index
    book.close()

    assert "Example 9.1.1" in book_text
    assert "Try It 9.1.1" in book_text
    assert "Exercise 9.1.1" in book_text
    assert "Exercise 9.1.10" in book_text
    assert fixtures.EXAMPLE_9_1_1 in book_text
    assert fixtures.TRYIT_9_1_1 in book_text
    assert fixtures.EXERCISE_9_1_1 in book_text
    assert fixtures.EXERCISE_9_1_10 in book_text
    assert fixtures.REVIEW_9_1_1 in book_text
    assert fixtures.SECTION_9_1_1 in book_text
    assert fixtures.THEOREM_2_1 in book_text
    assert fixtures.THEOREM_2_1_1 in book_text
    assert fixtures.THEOREM_2_10 in book_text
    assert fixtures.FIGURE_1_21 in book_text
    assert fixtures.TABLE_4_2 in book_text
    assert fixtures.HALL_THEOREM in book_text
    assert fixtures.HALL_SECTION in book_text
    assert fixtures.DEFINITION_4_5 in book_text
    assert fixtures.FIGURE_7_8 in book_text
    assert fixtures.TABLE_7_9 in book_text
    assert question_page is not None and figure_page is not None
    assert figure_page == question_page + 1

    homework = pymupdf.open(stress_paths["homework"])
    homework_text = "\n".join(page.get_text("text") for page in homework)
    homework.close()
    for line in fixtures.HOMEWORK_LINES:
        assert line in homework_text

    scanned = pymupdf.open(stress_paths["scanned"])
    scanned_text = "".join(page.get_text("text") for page in scanned).strip()
    scanned.close()
    assert scanned_text == ""


def test_bare_number_prefers_exercise_over_example_and_tryit(book_index: Any) -> None:
    """Bare 9.1.1 is the exercise. Explicit Example and Try It keep their sentences."""
    bare = _rendered(book_index, "9.1.1")
    example = _rendered(book_index, "Example 9.1.1")
    try_it = _rendered(book_index, "Try It 9.1.1")
    named_exercise = _rendered(book_index, "Exercise 9.1.1")

    assert fixtures.EXERCISE_9_1_1 in bare
    assert fixtures.EXAMPLE_9_1_1 not in bare
    assert fixtures.TRYIT_9_1_1 not in bare
    assert fixtures.REVIEW_9_1_1 not in bare
    assert fixtures.SECTION_9_1_1 not in bare

    assert fixtures.EXAMPLE_9_1_1 in example
    assert fixtures.EXERCISE_9_1_1 not in example
    assert fixtures.TRYIT_9_1_1 not in example

    assert fixtures.TRYIT_9_1_1 in try_it
    assert fixtures.EXERCISE_9_1_1 not in try_it
    assert fixtures.EXAMPLE_9_1_1 not in try_it

    assert fixtures.EXERCISE_9_1_1 in named_exercise
    assert fixtures.EXAMPLE_9_1_1 not in named_exercise
    assert fixtures.TRYIT_9_1_1 not in named_exercise

    bare_refs = parse_citation("9.1.1")
    assert len(bare_refs) == 1
    assert _leaf_number(bare_refs[0]) == 1
    _assert_not_example_role(bare_refs[0])


def test_cite_9_1_1_does_not_return_9_1_10(book_index: Any) -> None:
    """A hit on 9.1.1 must not be the longer label 9.1.10."""
    rendered = _rendered(book_index, "9.1.1")
    refs = parse_citation("9.1.1")

    assert len(refs) == 1
    assert _leaf_number(refs[0]) == 1
    assert fixtures.EXERCISE_9_1_1 in rendered
    assert fixtures.EXERCISE_9_1_10 not in rendered
    assert fixtures.exercise_9_1_body(2) not in rendered


def test_odd_problems_expand_to_odd_numbers_only(book_index: Any) -> None:
    """'odd problems in 9.1, 1-21' is 1, 3, ..., 21 and not the evens."""
    citation = "odd problems in 9.1, 1-21"
    refs = parse_citation(citation)
    numbers = [_leaf_number(ref) for ref in refs]
    assert numbers == ODD_NUMBERS
    for ref in refs:
        _assert_section_9_1(ref)
        _assert_not_example_role(ref)

    rendered = _rendered(book_index, citation)
    for number in ODD_NUMBERS:
        assert fixtures.exercise_9_1_body(number) in rendered
    for number in EVEN_NUMBERS:
        assert fixtures.exercise_9_1_body(number) not in rendered


def test_review_and_section_exercises_need_the_set_name(book_index: Any) -> None:
    """Review Exercise 9.1.1 and Section Exercise 9.1.1 are different objects."""
    review_refs = parse_citation("Review Exercise 9.1.1")
    section_refs = parse_citation("Section Exercise 9.1.1")
    assert len(review_refs) == 1
    assert len(section_refs) == 1
    if _public_fields(review_refs[0]) == _public_fields(section_refs[0]):
        pytest.xfail(
            "missing behavior: Review Exercise 9.1.1 and Section Exercise 9.1.1 "
            "parse to identical refs, so a citation cannot name which set"
        )

    review = _rendered(book_index, "Review Exercise 9.1.1")
    section = _rendered(book_index, "Section Exercise 9.1.1")
    assert fixtures.REVIEW_9_1_1 in review
    assert fixtures.SECTION_9_1_1 not in review
    assert fixtures.EXERCISE_9_1_1 not in review
    assert fixtures.SECTION_9_1_1 in section
    assert fixtures.REVIEW_9_1_1 not in section
    assert fixtures.EXERCISE_9_1_1 not in section
    assert review != section


def test_named_theorem_figure_and_data_table_are_rendered(book_index: Any) -> None:
    """Exercise 3.4.2 names three objects. Theorem 2.10 stays out."""
    rendered = _rendered(book_index, "Exercise 3.4.2")
    assert "estimate the class average" in rendered
    assert fixtures.THEOREM_2_1 in rendered
    assert fixtures.FIGURE_1_21 in rendered
    assert fixtures.TABLE_4_2 in rendered
    assert fixtures.THEOREM_2_10 not in rendered
    assert fixtures.THEOREM_2_1_1 not in rendered
    assert fixtures.FILLER_FENCES not in rendered
    assert fixtures.FILLER_ORIGAMI not in rendered


def test_close_names_attach_only_the_named_result(book_index: Any) -> None:
    """Theorem 2.1 is not 2.1.1, and Hall's Theorem is not section 5.2."""
    rendered = _rendered(book_index, "Exercise 2.3.5")
    assert "Justify the claim" in rendered
    assert fixtures.THEOREM_2_1 in rendered
    assert fixtures.HALL_THEOREM in rendered
    assert fixtures.THEOREM_2_1_1 not in rendered
    assert fixtures.THEOREM_2_10 not in rendered
    assert fixtures.HALL_SECTION not in rendered
    assert fixtures.LEMMA_BOUNDARY not in rendered


def test_cited_problem_and_definition_are_pulled_once(book_index: Any) -> None:
    """Exercise 4.2.8 cites 4.2.7, which cites Definition 4.5. The chain stops."""
    rendered = _rendered(book_index, "Exercise 4.2.8", timeout_seconds=5)
    assert fixtures.PROBLEM_4_2_8 in rendered
    assert fixtures.PROBLEM_4_2_7 in rendered
    assert fixtures.DEFINITION_4_5 in rendered
    assert _plain(rendered).count(_plain(fixtures.DEFINITION_4_5)) == 1
    assert _plain(rendered).count(_plain(fixtures.PROBLEM_4_2_7)) == 1
    assert fixtures.SENTINEL_ZEBRA not in rendered
    assert fixtures.DEFINITION_4_50 not in rendered


def test_figure_and_table_on_the_next_page_are_attached(book_index: Any) -> None:
    """Exercise 7.4.3 names a figure and a table that start on the next page."""
    rendered = _rendered(book_index, "Exercise 7.4.3")
    assert "Interpret Figure 7.8 and Table 7.9" in rendered
    assert fixtures.FIGURE_7_8 in rendered
    assert fixtures.TABLE_7_9 in rendered
    assert fixtures.SENTINEL_KALEIDOSCOPE not in rendered


def test_image_only_pdf_raises_and_is_not_ocrd(stress_paths: dict[str, Path]) -> None:
    """A drawing-only PDF is an error. The indexer must not OCR it."""
    error_type = no_text_error_type()
    with pytest.raises(error_type) as caught:
        index_textbook(stress_paths["scanned"])
    message = str(caught.value).lower()
    assert message.strip()
    assert any(
        needle in message
        for needle in (
            "text layer",
            "no text",
            "without text",
            "no extractable text",
            "scanned",
            "not a text",
        )
    ), message
    assert "tesseract" not in message
    assert "ocr failed" not in message
    assert "ocr error" not in message


# --- public API bindings (call names only; assertions live above) ---


def _require_package() -> None:
    pytest.importorskip("hw2tex")


def parse_citation(text: str) -> list[Any]:
    """Parse one homework line into ProblemRef objects. Unresolved lines fail."""
    _require_package()
    parsed, unresolved = _call_parse(text)
    assert not unresolved, f"unresolved citation {text!r}: {unresolved}"
    assert parsed, f"no refs parsed from {text!r}"
    return list(parsed)


def index_textbook(path: Path) -> Any:
    _require_package()
    from hw2tex.index import index_textbook as index_pdf

    return index_pdf(path)


def no_text_error_type() -> type[BaseException]:
    _require_package()
    from hw2tex.index import NoTextLayerError

    return NoTextLayerError


def _call_parse(text: str) -> tuple[list[Any], list[Any]]:
    from hw2tex.refs import parse_refs

    result = parse_refs(text)
    if isinstance(result, tuple) and len(result) == 2:
        return list(result[0]), list(result[1])
    refs = getattr(result, "refs", None)
    unresolved = getattr(result, "unresolved", None)
    if refs is None or unresolved is None:
        raise AssertionError(f"parse_refs returned {type(result).__name__}, expected refs and unresolved")
    return list(refs), list(unresolved)


def _rendered(index: Any, citation: str, timeout_seconds: int | None = None) -> str:
    refs = parse_citation(citation)
    if timeout_seconds is None:
        resolved = _call_resolve(refs, index)
    else:
        resolved = _call_with_timeout(timeout_seconds, _call_resolve, refs, index)
    latex = _call_latex(resolved, citation)
    rendered = _plain(latex)
    assert rendered.strip(), f"empty render for {citation!r}"
    return rendered


def _call_resolve(refs: list[Any], index: Any) -> Any:
    from hw2tex.resolve import resolve_refs

    return resolve_refs(refs, index)


def _call_latex(resolved: Any, citation: str) -> str:
    from hw2tex.latex import render_latex

    try:
        return render_latex(resolved)
    except TypeError:
        return render_latex(resolved, title=citation)


def _call_with_timeout(seconds: int, func, *args):
    def _handle_alarm(signum, frame):
        raise TimeoutError(
            "resolve did not return; the problem-citation chain did not stop"
        )

    previous = signal.signal(signal.SIGALRM, _handle_alarm)
    signal.alarm(seconds)
    try:
        return func(*args)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def _assert_not_example_role(ref: Any) -> None:
    role = getattr(ref, "role", None)
    if role is None:
        return
    label = str(getattr(role, "value", role)).lower()
    assert label not in {"example", "tryit", "try_it", "try-it"}, ref


def _leaf_number(ref: Any) -> int:
    number = getattr(ref, "number")
    if isinstance(number, int) and not isinstance(number, bool):
        return number
    text = str(number).strip()
    if re.fullmatch(r"\d+", text):
        return int(text)
    if re.fullmatch(r"\d+(?:\.\d+)+", text):
        return int(text.split(".")[-1])
    raise AssertionError(f"expected a problem number on {ref!r}")


def _assert_section_9_1(ref: Any) -> None:
    chapter = getattr(ref, "chapter", None)
    section = getattr(ref, "section", None)
    number = str(getattr(ref, "number", ""))
    raw = str(getattr(ref, "raw", ""))
    chapter_ok = str(chapter) == "9"
    section_text = "" if section is None else str(section)
    ok = (
        (chapter_ok and section_text in {"1", "01", "9.1"})
        or section_text == "9.1"
        or number.startswith("9.1.")
        or re.search(r"\b9\.1\b", raw) is not None
    )
    assert ok, f"expected section 9.1 on {ref!r}"


def _public_fields(ref: Any) -> dict[str, Any]:
    if is_dataclass(ref):
        return asdict(ref)
    if hasattr(ref, "__dict__"):
        return dict(vars(ref))
    return {"value": ref}


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
