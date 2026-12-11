"""Resolver tests: role preference, attachments, and page filtering."""

from __future__ import annotations

from hw2tex.index import index_textbook
from hw2tex.models import ProblemRef
from hw2tex.refs import parse_refs
from hw2tex.resolve import find_mentions, resolve_refs


def _ref(**kwargs) -> ProblemRef:
    base = dict(
        chapter=None,
        section=None,
        number=None,
        role="problem",
        parts=(),
        page=None,
        raw="",
        local_id=None,
    )
    base.update(kwargs)
    return ProblemRef(**base)


def _blob(item) -> str:
    parts = [item.match.text if item.match else "", item.local_body]
    parts.extend(attachment.text for attachment in item.attachments)
    return "\n".join(parts)


def test_mention_numbers_are_exact() -> None:
    mentions = find_mentions("Use Theorem 2.1 and also Theorem 2.10 and Theorem 2.1.1.")
    theorems = [numbers for role, numbers, _variant in mentions if role == "theorem"]
    assert ("2", "1") in theorems
    assert ("2", "10") in theorems
    assert ("2", "1", "1") in theorems
    assert find_mentions("Theorem 2.10") == [("theorem", ("2", "10"), None)]


def test_bare_number_prefers_question_and_leaves_example_unresolved(fixtures, sentences) -> None:
    index = index_textbook(fixtures["textbook"], use_cache=False)
    bare = resolve_refs(parse_refs("9.1.1").refs, index)[0]
    example = resolve_refs(parse_refs("Example 9.1.1").refs, index)[0]
    missing = resolve_refs(parse_refs("9.1.2").refs, index)[0]

    assert bare.status == "resolved"
    assert sentences.QUESTION_911 in bare.match.text
    assert sentences.EXAMPLE_911 not in _blob(bare)

    assert example.status == "resolved"
    assert sentences.EXAMPLE_911 in example.match.text
    assert sentences.QUESTION_911 not in example.match.text

    assert missing.status == "unresolved"
    assert missing.match is None
    assert any(obj.role == "example" and sentences.EXAMPLE_912 in obj.text for obj in missing.near)


def test_theorem_figure_table_and_drawing(fixtures, sentences) -> None:
    index = index_textbook(fixtures["textbook"], use_cache=False)
    by_raw = {item.ref.raw: item for item in resolve_refs(parse_refs(open_sheet(fixtures)).refs, index)}

    theorem = by_raw["Question 2.4"]
    blob = _blob(theorem)
    assert sentences.THEOREM_21 in blob
    assert sentences.THEOREM_210 not in blob
    assert sentences.THEOREM_211 not in blob

    figure = by_raw["Question 6.3"]
    assert sentences.FIGURE_121 in _blob(figure)
    assert figure.match.page != next(
        attachment.page for attachment in figure.attachments if attachment.numbers == ("1", "21")
    )

    drawing = by_raw["Question 4.9"]
    assert any(attachment.kind in {"drawing", "image"} for attachment in drawing.attachments)

    table = by_raw["Question 6.4"]
    assert sentences.TABLE_ADA in table.match.text
    assert any(attachment.kind == "table" for attachment in table.attachments)

    named = by_raw["Question 5.4"]
    assert "bipartite" in _blob(named).lower() or sentences.HALL_THEOREM in _blob(named)
    assert "classroom seating" not in _blob(named)

    plain = by_raw["Question 5.9"]
    assert sentences.QUESTION_59 in plain.match.text
    assert "classroom seating" not in plain.match.text
    assert not any(attachment.kind == "theorem" for attachment in plain.attachments)


def test_page_mismatch_does_not_promote_example(fixtures, sentences) -> None:
    index = index_textbook(fixtures["textbook"], use_cache=False)
    question = next(obj for obj in index.objects if obj.role == "question" and obj.numbers == ("10", "2", "7"))
    example = next(obj for obj in index.objects if obj.role == "example" and obj.numbers == ("10", "2", "7"))
    assert question.page != example.page
    ref = _ref(
        chapter=10,
        section=2,
        number=7,
        role="question",
        page=example.printed_page,
        raw="question 10.2.7",
    )
    item = resolve_refs([ref], index)[0]
    assert item.status == "unresolved"
    assert item.match is None
    assert sentences.EXAMPLE_1027 not in _blob(item)


def test_local_body_is_kept(fixtures) -> None:
    index = index_textbook(fixtures["textbook"], use_cache=False)
    parsed = parse_refs("Problem 2.\nShow that every even integer is divisible by two.")
    item = resolve_refs(parsed.refs, index, local_bodies=parsed.local_bodies)[0]
    assert item.status == "local"
    assert "divisible by two" in item.local_body
    assert item.match is None


def test_period_ended_label_is_the_question_not_the_example(tmp_path) -> None:
    """A book label like 11.3.1. is the question. Example 11.3.1. stays the example."""
    import pymupdf as fitz

    from hw2tex.config import BookConfig

    pdf = tmp_path / "period-book.pdf"
    document = fitz.open()
    page = document.new_page(width=612, height=792)
    page.insert_text((72, 80), "11.3.1. Count the orchard weights marked token-period-question.")
    page.insert_text((72, 140), "Example 11.3.1. Worked mint marked token-period-example.")
    page.insert_text((72, 200), "11.3 Section heading is not a problem.")
    page.insert_text((72, 260), "11.3.2 stays a wrapped fragment token-not-a-label")
    document.save(pdf)
    document.close()

    index = index_textbook(
        pdf,
        BookConfig(name="larsen", numbering="triple", page_offset=0, default_role="question"),
        use_cache=False,
    )
    item = resolve_refs(parse_refs("page 1, question 11.3.1").refs, index)[0]
    assert item.status == "resolved"
    assert item.match is not None
    assert item.match.role == "question"
    assert item.match.numbers == ("11", "3", "1")
    assert item.match.printed_page == 1
    assert "token-period-question" in item.match.text
    assert "token-period-example" not in item.match.text

    example = resolve_refs(parse_refs("Example 11.3.1").refs, index)[0]
    assert example.status == "resolved"
    assert example.match is not None
    assert example.match.role == "example"
    assert "token-period-example" in example.match.text

    wrong_page = resolve_refs(parse_refs("page 9, question 11.3.1").refs, index)[0]
    assert wrong_page.status == "unresolved"
    assert wrong_page.match is None
    assert not any(obj.numbers == ("11", "3", "2") for obj in index.objects)
    assert not any(obj.role == "question" and obj.numbers == ("11", "3") for obj in index.objects)


def open_sheet(fixtures) -> str:
    from hw2tex.extract import read_pdf

    return read_pdf(fixtures["figures"]).text
