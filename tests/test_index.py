"""Index and PDF-reader tests against the synthetic textbook."""

from __future__ import annotations

from pathlib import Path

import pytest

from hw2tex.extract import NoTextLayerError, crop_region, printed_page_number, read_pdf
from hw2tex.index import index_textbook
from hw2tex.config import load_config

ROOT = Path(__file__).resolve().parents[1]


def _one(index, role: str, numbers: tuple[str, ...]):
    hits = [obj for obj in index.objects if obj.role == role and obj.numbers == numbers]
    assert len(hits) == 1, [(obj.role, obj.numbers, obj.name) for obj in index.objects if obj.numbers == numbers]
    return hits[0]


def test_printed_page_offset_formula() -> None:
    assert printed_page_number(12, 11) == 1
    assert printed_page_number(1, 0) == 1


def test_read_pdf_text_pages_and_crop(fixtures, sentences, tmp_path: Path) -> None:
    document = read_pdf(fixtures["textbook"], page_offset=0)
    assert document.pages
    assert all(page.number == index + 1 for index, page in enumerate(document.pages))
    assert sentences.QUESTION_911 in document.text
    assert sentences.EXAMPLE_911 in document.text
    question_line = next(line for page in document.pages for line in page.lines if sentences.QUESTION_911 in line.text)
    example_line = next(line for page in document.pages for line in page.lines if sentences.EXAMPLE_911 in line.text)
    assert question_line.page == example_line.page
    assert question_line.page >= 1
    assert question_line.printed_page == question_line.page
    assert question_line.bbox[2] > question_line.bbox[0]

    offset = read_pdf(fixtures["textbook"], page_offset=11)
    assert offset.pages[0].printed_page == offset.pages[0].number - 11

    dest = tmp_path / "line.png"
    crop_region(fixtures["textbook"], question_line.page, question_line.bbox, dest)
    blob = dest.read_bytes()
    assert blob.startswith(b"\x89PNG")
    assert len(blob) > 200


def test_scanned_pdf_raises(fixtures) -> None:
    with pytest.raises(NoTextLayerError) as caught:
        read_pdf(fixtures["scanned"])
    message = str(caught.value).lower()
    assert "text layer" in message
    assert "scanned" in message


def test_index_separates_question_example_and_heading(fixtures, sentences) -> None:
    index = index_textbook(fixtures["textbook"], use_cache=False)
    question = _one(index, "question", ("9", "1", "1"))
    example = _one(index, "example", ("9", "1", "1"))
    only_example = _one(index, "example", ("9", "1", "2"))
    assert question.page == example.page
    assert sentences.QUESTION_911 in question.text
    assert sentences.EXAMPLE_911 not in question.text
    assert sentences.EXAMPLE_911 in example.text
    assert sentences.QUESTION_911 not in example.text
    assert sentences.EXAMPLE_912 in only_example.text
    assert index.with_role("question", ("9", "1", "2")) == []
    assert all(sentences.HALL_SECTION not in obj.text for obj in index.objects)
    assert not any(
        obj.numbers == ("5", "2") and obj.role in {"question", "exercise", "problem", "theorem"}
        for obj in index.objects
    )
    hall = next(obj for obj in index.objects if obj.role == "theorem" and obj.name == "Hall's Theorem")
    assert sentences.HALL_THEOREM in hall.text
    assert "classroom seating" not in hall.text


def test_cross_page_region_and_nearby_labels(fixtures, sentences) -> None:
    index = index_textbook(fixtures["textbook"], use_cache=False)
    split = _one(index, "question", ("4", "8"))
    assert sentences.SPLIT_BEFORE in split.text
    assert sentences.SPLIT_AFTER in split.text
    assert len({span.page for span in split.spans}) >= 2
    theorem = _one(index, "theorem", ("2", "1"))
    other = _one(index, "theorem", ("2", "10"))
    dotted = _one(index, "theorem", ("2", "1", "1"))
    assert sentences.THEOREM_21 in theorem.text
    assert sentences.THEOREM_210 not in theorem.text
    assert sentences.THEOREM_211 not in theorem.text
    assert sentences.THEOREM_210 in other.text
    assert sentences.THEOREM_21 not in dotted.text


def test_larsen_config_offset_changes_printed_pages(fixtures) -> None:
    config = load_config(ROOT / "configs" / "larsen.toml")
    assert config.page_offset == 11
    index = index_textbook(fixtures["textbook"], config, use_cache=False)
    assert index.objects
    assert all(obj.printed_page == obj.page - 11 for obj in index.objects)
    verstraete = load_config(ROOT / "configs" / "verstraete.toml")
    assert verstraete.page_offset == 0
    islr = load_config(ROOT / "configs" / "islr.toml")
    assert islr.numbering == "conceptual"
