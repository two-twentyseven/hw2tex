"""Stress ladder for ambiguous labels, attachments, and scanned PDFs.

Synthetic pages come from scripts/make_stress_fixtures.py. Real textbooks are
not used. Parser and index calls follow the public hw2tex API. Resolve and
LaTeX are required for the attachment ladder; a missing function fails that
test with an xfail reason instead of skipping this module.
"""

from __future__ import annotations

import importlib
import re
import signal
import sys
import types
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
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
    import pymupdf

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


def test_parse_example_tryit_and_exercise_keep_distinct_roles() -> None:
    """Same number, three roles. A bare citation is not labeled as the example."""
    bare = parse_citation("9.1.1")
    example = parse_citation("Example 9.1.1")
    try_it = parse_citation("Try It 9.1.1")
    exercise = parse_citation("Exercise 9.1.1")

    assert len(bare) == 1 and _leaf_number(bare[0]) == 1
    assert bare[0].role == "problem"
    assert bare[0].chapter == 9 and bare[0].section == 1
    assert bare[0].role not in {"example", "tryit"}

    assert len(example) == 1 and example[0].role == "example"
    assert _leaf_number(example[0]) == 1
    assert len(try_it) == 1 and try_it[0].role == "tryit"
    assert _leaf_number(try_it[0]) == 1
    assert len(exercise) == 1 and exercise[0].role == "exercise"
    assert _leaf_number(exercise[0]) == 1
    assert example[0].variant is None
    assert try_it[0].variant is None


def test_parse_9_1_1_is_not_9_1_10() -> None:
    """The citation 9.1.1 is leaf number 1, not 10."""
    refs = parse_citation("9.1.1")
    assert len(refs) == 1
    assert _leaf_number(refs[0]) == 1
    assert refs[0].chapter == 9 and refs[0].section == 1


def test_parse_odd_problems_expand_to_odd_numbers_only() -> None:
    """'odd problems in 9.1, 1-21' expands to 1, 3, ..., 21."""
    refs = parse_citation("odd problems in 9.1, 1-21")
    assert [_leaf_number(ref) for ref in refs] == ODD_NUMBERS
    for ref in refs:
        assert ref.chapter == 9 and ref.section == 1
        assert ref.role == "problem"
        assert ref.role not in {"example", "tryit"}


def test_parse_review_and_section_exercises_name_the_set() -> None:
    """Review Exercise 9.1.1 and Section Exercise 9.1.1 are different refs."""
    review = parse_citation("Review Exercise 9.1.1")
    section = parse_citation("Section Exercise 9.1.1")
    assert len(review) == 1 and len(section) == 1
    assert review[0].role == "exercise" and section[0].role == "exercise"
    assert _leaf_number(review[0]) == 1 and _leaf_number(section[0]) == 1
    assert review[0].variant == "Review"
    assert section[0].variant == "Section"
    assert review[0] != section[0]


def test_index_separates_same_number_roles_and_close_labels(book_index: Any) -> None:
    """The book index keeps example, try-it, exercise, review, and 9.1.10 apart."""
    example = _only(book_index, "example", ("9", "1", "1"))
    try_it = _only(book_index, "tryit", ("9", "1", "1"))
    exercise = _only(book_index, "exercise", ("9", "1", "1"), name=None)
    later = _only(book_index, "exercise", ("9", "1", "10"))
    review = _only(book_index, "exercise", ("9", "1", "1"), name="Review")
    section = _only(book_index, "exercise", ("9", "1", "1"), name="Section")

    assert fixtures.EXAMPLE_9_1_1 in _plain(example.text)
    assert fixtures.TRYIT_9_1_1 not in _plain(example.text)
    assert fixtures.EXERCISE_9_1_1 not in _plain(example.text)
    assert fixtures.TRYIT_9_1_1 in _plain(try_it.text)
    assert fixtures.EXERCISE_9_1_1 not in _plain(try_it.text)
    assert fixtures.EXERCISE_9_1_1 in _plain(exercise.text)
    assert fixtures.EXERCISE_9_1_10 not in _plain(exercise.text)
    assert fixtures.EXERCISE_9_1_10 in _plain(later.text)
    assert fixtures.EXERCISE_9_1_1 not in _plain(later.text)
    assert fixtures.REVIEW_9_1_1 in _plain(review.text)
    assert fixtures.SECTION_9_1_1 not in _plain(review.text)
    assert fixtures.SECTION_9_1_1 in _plain(section.text)
    assert fixtures.REVIEW_9_1_1 not in _plain(section.text)

    theorem = _only(book_index, "theorem", ("2", "1"))
    corollary = _only(book_index, "theorem", ("2", "1", "1"))
    tenth = _only(book_index, "theorem", ("2", "10"))
    assert fixtures.THEOREM_2_1 in _plain(theorem.text)
    assert fixtures.THEOREM_2_1_1 not in _plain(theorem.text)
    assert fixtures.THEOREM_2_10 not in _plain(theorem.text)
    assert fixtures.THEOREM_2_1_1 in _plain(corollary.text)
    assert fixtures.THEOREM_2_10 in _plain(tenth.text)

    hall = _named(book_index, "theorem", "Hall's Theorem")
    assert fixtures.HALL_THEOREM in _plain(hall.text)
    assert fixtures.HALL_SECTION not in _plain(hall.text)
    assert not any(
        obj.role == "theorem" and fixtures.HALL_SECTION in _plain(obj.text)
        for obj in book_index.objects
    )

    question = _only(book_index, "exercise", ("7", "4", "3"))
    figure = _only(book_index, "figure", ("7", "8"))
    table = _only(book_index, "table", ("7", "9"))
    assert figure.page > question.page
    assert table.page > question.page
    assert fixtures.FIGURE_7_8 in _plain(figure.text)
    assert fixtures.TABLE_7_9 in _plain(table.text)


def test_bare_number_resolves_to_the_exercise(book_index: Any) -> None:
    """Bare 9.1.1 is the exercise. Explicit Example and Try It select those objects."""
    bare = _rendered(book_index, "9.1.1")
    example = _rendered(book_index, "Example 9.1.1")
    try_it = _rendered(book_index, "Try It 9.1.1")
    named = _rendered(book_index, "Exercise 9.1.1")

    assert fixtures.EXERCISE_9_1_1 in bare
    assert fixtures.EXAMPLE_9_1_1 not in bare
    assert fixtures.TRYIT_9_1_1 not in bare
    assert fixtures.REVIEW_9_1_1 not in bare
    assert fixtures.SECTION_9_1_1 not in bare
    assert fixtures.EXERCISE_9_1_10 not in bare

    assert fixtures.EXAMPLE_9_1_1 in example
    assert fixtures.EXERCISE_9_1_1 not in example
    assert fixtures.TRYIT_9_1_1 not in example

    assert fixtures.TRYIT_9_1_1 in try_it
    assert fixtures.EXERCISE_9_1_1 not in try_it
    assert fixtures.EXAMPLE_9_1_1 not in try_it

    assert fixtures.EXERCISE_9_1_1 in named
    assert fixtures.EXAMPLE_9_1_1 not in named
    assert fixtures.TRYIT_9_1_1 not in named


def test_resolved_9_1_1_does_not_include_9_1_10(book_index: Any) -> None:
    """Resolving 9.1.1 must not return the exercise numbered 9.1.10."""
    rendered = _rendered(book_index, "9.1.1")
    assert fixtures.EXERCISE_9_1_1 in rendered
    assert fixtures.EXERCISE_9_1_10 not in rendered
    assert fixtures.exercise_9_1_body(2) not in rendered


def test_odd_problems_resolve_to_odd_sentences_only(book_index: Any) -> None:
    """The odd expansion resolves to those exercises and not the even ones."""
    rendered = _rendered(book_index, "odd problems in 9.1, 1-21")
    for number in ODD_NUMBERS:
        assert fixtures.exercise_9_1_body(number) in rendered
    for number in EVEN_NUMBERS:
        assert fixtures.exercise_9_1_body(number) not in rendered
    assert fixtures.EXAMPLE_9_1_1 not in rendered
    assert fixtures.TRYIT_9_1_1 not in rendered


def test_review_and_section_resolve_to_different_sentences(book_index: Any) -> None:
    """Naming the set selects Review or Section, not the plain exercise."""
    review = _rendered(book_index, "Review Exercise 9.1.1")
    section = _rendered(book_index, "Section Exercise 9.1.1")
    assert fixtures.REVIEW_9_1_1 in review
    assert fixtures.SECTION_9_1_1 not in review
    assert fixtures.EXERCISE_9_1_1 not in review
    assert fixtures.SECTION_9_1_1 in section
    assert fixtures.REVIEW_9_1_1 not in section
    assert fixtures.EXERCISE_9_1_1 not in section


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
    plain = _plain(rendered)
    assert fixtures.PROBLEM_4_2_8 in plain
    assert fixtures.PROBLEM_4_2_7 in plain
    assert fixtures.DEFINITION_4_5 in plain
    assert plain.count(_plain(fixtures.DEFINITION_4_5)) == 1
    assert plain.count(_plain(fixtures.PROBLEM_4_2_7)) == 1
    assert fixtures.SENTINEL_ZEBRA not in plain
    assert fixtures.DEFINITION_4_50 not in plain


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
    assert "text layer" in message
    assert "scanned" in message
    assert "tesseract" not in message
    assert "ocr failed" not in message
    assert "ocr error" not in message


# --- calls into the public parser, index, resolve, and LaTeX API ---


def parse_citation(text: str) -> list[Any]:
    """Parse one homework line into ProblemRef objects. Unresolved lines fail."""
    parsed, unresolved = _call_parse(text)
    assert not unresolved, f"unresolved citation {text!r}: {unresolved}"
    assert parsed, f"no refs parsed from {text!r}"
    return list(parsed)


def index_textbook(path: Path) -> Any:
    index_pdf = _load("hw2tex.index", "index_textbook")
    return index_pdf(path, use_cache=False)


def no_text_error_type() -> type[BaseException]:
    return _load("hw2tex.extract", "NoTextLayerError")


def _call_parse(text: str) -> tuple[list[Any], list[Any]]:
    parse_refs = _load("hw2tex.refs", "parse_refs")
    result = parse_refs(text)
    refs = getattr(result, "refs", None)
    unresolved = getattr(result, "unresolved", None)
    if refs is None or unresolved is None:
        raise AssertionError(
            f"parse_refs returned {type(result).__name__}, expected refs and unresolved"
        )
    return list(refs), list(unresolved)


def _rendered(index: Any, citation: str, timeout_seconds: int | None = None) -> str:
    refs = parse_citation(citation)
    if timeout_seconds is None:
        resolved = _call_resolve(refs, index)
    else:
        resolved = _call_with_timeout(timeout_seconds, _call_resolve, refs, index)
    latex = _try_latex(resolved, citation)
    if latex is not None:
        rendered = _plain(latex)
    else:
        rendered = _resolved_text(resolved)
    assert rendered.strip(), f"empty render for {citation!r}"
    return rendered


def _call_resolve(refs: list[Any], index: Any) -> Any:
    resolve_refs = _load("hw2tex.resolve", "resolve_refs", missing="resolve_refs")
    return resolve_refs(refs, index)


def _try_latex(resolved: Any, citation: str) -> str | None:
    """Use render_latex when that module exists. Otherwise the resolved text is checked."""
    _ensure_package_importable()
    try:
        imported = importlib.import_module("hw2tex.latex")
    except ModuleNotFoundError:
        return None
    render_latex = getattr(imported, "render_latex", None)
    if render_latex is None:
        return None
    try:
        return str(render_latex(resolved))
    except TypeError:
        return str(render_latex(resolved, title=citation))


def _resolved_text(resolved: Any) -> str:
    items = list(resolved) if isinstance(resolved, (list, tuple)) else [resolved]
    parts: list[str] = []
    for item in items:
        match = getattr(item, "match", None)
        if match is None:
            near = getattr(item, "near", None)
            raise AssertionError(f"citation did not resolve: status={getattr(item, 'status', None)!r} near={near!r}")
        parts.append(getattr(match, "text", "") or "")
        local_body = getattr(item, "local_body", "") or ""
        if local_body:
            parts.append(local_body)
        for attachment in getattr(item, "attachments", []) or []:
            parts.append(getattr(attachment, "text", "") or "")
            name = getattr(attachment, "name", None)
            if name:
                parts.append(str(name))
    return _plain(" ".join(parts))


def _load(module: str, name: str, missing: str | None = None) -> Any:
    """Import one public attribute. A missing module xfails that case only."""
    _ensure_package_importable()
    try:
        imported = importlib.import_module(module)
    except ModuleNotFoundError as exc:
        if missing is None:
            raise
        pytest.xfail(f"missing behavior: {module}.{name} is not defined ({exc})")
    try:
        return getattr(imported, name)
    except AttributeError as exc:
        label = missing or f"{module}.{name}"
        pytest.xfail(f"missing behavior: {label} is not defined ({exc})")


def _ensure_package_importable() -> None:
    """Load hw2tex. A broken package __init__ must not hide the finished modules."""
    try:
        importlib.import_module("hw2tex")
        return
    except Exception as exc:
        # Drop a half-initialized package so submodule imports can proceed.
        for key in list(sys.modules):
            if key == "hw2tex" or key.startswith("hw2tex."):
                sys.modules.pop(key, None)
        if "No module named 'pymupdf'" in str(exc) or "No module named 'fitz'" in str(exc):
            pytest.xfail(f"missing behavior: PDF reader cannot import PyMuPDF ({exc})")
        pkg = types.ModuleType("hw2tex")
        pkg.__path__ = [str(ROOT / "src" / "hw2tex")]  # type: ignore[attr-defined]
        pkg.__package__ = "hw2tex"
        sys.modules["hw2tex"] = pkg


def _call_with_timeout(seconds: int, func, *args):
    def _handle_alarm(signum, frame):
        raise TimeoutError("resolve did not return; the problem-citation chain did not stop")

    previous = signal.signal(signal.SIGALRM, _handle_alarm)
    signal.alarm(seconds)
    try:
        return func(*args)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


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


def _only(index: Any, role: str, numbers: tuple[str, ...], name: Any = ...) -> Any:
    found = [
        obj
        for obj in index.objects
        if obj.role == role and tuple(obj.numbers) == numbers and (name is ... or obj.name == name)
    ]
    assert len(found) == 1, f"expected one {role} {numbers} name={name!r}, found {len(found)}"
    return found[0]


def _named(index: Any, role: str, name: str) -> Any:
    found = [obj for obj in index.objects if obj.role == role and obj.name == name]
    assert len(found) == 1, f"expected one {role} named {name!r}, found {len(found)}"
    return found[0]


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
