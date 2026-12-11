"""Resolver tests: role preference, attachments, and page filtering."""

from __future__ import annotations

from hw2tex.index import index_textbook
from hw2tex.latex import render_latex
from hw2tex.models import Attachment, IndexedObject, ProblemRef, ResolvedProblem
from hw2tex.refs import parse_refs
from hw2tex.resolve import find_mentions, missing_statement, resolve_refs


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


def test_label_only_token_needs_an_attached_table() -> None:
    """A label plus a named token is not a finished problem until its table is attached."""
    body = "Question 6.1 marked token-sample-one."
    assert missing_statement(body, []) is not None
    doubled = "Question 6.1. Question 6.1"
    table = Attachment(
        kind="table",
        text="Tree\tCount\nAlder\t4\nBirch\t9",
        numbers=("6", "1"),
    )
    assert missing_statement(doubled, [table]) is not None
    assert missing_statement(body, [table]) is None

    bare = _labeled(body, [])
    finished = _labeled(body, [table])
    open_sheet = render_latex([bare])
    closed_sheet = render_latex([finished])
    assert "Incomplete:" in open_sheet
    assert r"\begin{solution}" not in open_sheet
    assert "Incomplete" not in closed_sheet
    assert r"\begin{solution}" in closed_sheet
    assert "Alder" in closed_sheet and "4" in closed_sheet


def _labeled(body: str, attachments: list[Attachment]) -> ResolvedProblem:
    return ResolvedProblem(
        ref=ProblemRef(6, None, 1, "question", (), None, "Question 6.1", None),
        status="resolved",
        match=IndexedObject(
            role="question",
            numbers=("6", "1"),
            name=None,
            page=1,
            printed_page=1,
            text=body,
            bbox=(0.0, 0.0, 1.0, 1.0),
        ),
        attachments=list(attachments),
        near=[],
    )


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


def test_named_table_on_the_next_page_keeps_its_cells(tmp_path) -> None:
    """A question can name a table, case study, and figure that start on the next page.

    The table attachment keeps the text-layer cells. The section title is not an object.
    """
    import pymupdf as fitz

    from hw2tex.config import BookConfig

    pdf = tmp_path / "next-table.pdf"
    document = fitz.open()
    first = document.new_page(width=612, height=792)
    first.insert_text(
        (72, 80),
        "Question 8.1. Use Table 2.2 and the data given in Case Study 4.2.1 and Figure 2.3.",
    )
    first.insert_text((72, 110), "token-needs-table")
    second = document.new_page(width=612, height=792)
    second.insert_text((72, 72), "Table 2.2")
    second.insert_text((72, 96), "North row weights token-orchard-caption.")
    second.insert_text((72, 130), "Tree")
    second.insert_text((180, 130), "Grams")
    second.insert_text((72, 150), "Alder")
    second.insert_text((180, 150), "418")
    second.insert_text((72, 170), "Birch")
    second.insert_text((180, 170), "386")
    second.insert_text((72, 210), "Case Study 4.2.1")
    second.insert_text((72, 234), "The walk raised marker token-case-walk.")
    second.insert_text((72, 270), "4.2 Seating charts token-section-only.")
    second.insert_text((72, 310), "Figure 2.3")
    second.insert_text((72, 334), "A north-row scatter marked token-figure-note.")
    figure_box = fitz.Rect(72, 360, 210, 430)
    second.draw_rect(figure_box, color=(0.1, 0.2, 0.4), fill=(0.4, 0.6, 0.8), width=1.2)
    document.save(pdf)
    document.close()

    index = index_textbook(pdf, BookConfig(default_role="question"), use_cache=False)
    item = resolve_refs(parse_refs("Question 8.1").refs, index)[0]
    assert item.status == "resolved"
    assert item.match is not None
    assert "token-needs-table" in item.match.text
    assert item.match.page == 1

    tables = [attachment for attachment in item.attachments if attachment.kind == "table" and attachment.text]
    assert len(tables) == 1
    table = tables[0]
    assert table.page == 2
    assert table.numbers == ("2", "2")
    alder = next(line for line in table.text.splitlines() if "418" in line)
    birch = next(line for line in table.text.splitlines() if "386" in line)
    assert "Alder" in alder and "Birch" in birch
    assert "token-orchard-caption" in table.text
    assert "999" not in table.text

    blob = _blob(item)
    assert "token-case-walk" in blob
    assert "token-figure-note" in blob
    assert "token-section-only" not in blob
    drawing = next(attachment for attachment in item.attachments if attachment.kind == "drawing")
    assert drawing.bbox is not None
    assert drawing.page == 2
    assert abs(drawing.bbox[0] - figure_box.x0) < 2
    assert abs(drawing.bbox[1] - figure_box.y0) < 2
    assert abs(drawing.bbox[2] - figure_box.x1) < 2
    assert abs(drawing.bbox[3] - figure_box.y1) < 2


def test_column_distribution_stays_with_its_question(tmp_path) -> None:
    """A bare 11.3.1. keeps the binomial rows under it, not the question in the other column."""
    import pymupdf as fitz

    from hw2tex.config import BookConfig

    pdf = tmp_path / "columns.pdf"
    document = fitz.open()
    page = document.new_page(width=612, height=792)
    page.insert_text((72, 80), "11.3.1. Count token-left-question rows.")
    page.insert_text((72, 100), "Left note token-left-note here.")
    page.insert_text((72, 180), "0")
    page.insert_text((130, 180), "0.125")
    page.insert_text((72, 200), "1")
    page.insert_text((130, 200), "0.375")
    page.insert_text((340, 120), "11.3.2. Count token-right-question now.")
    page.insert_text((340, 146), "Right note token-right-note here.")
    later = document.new_page(width=612, height=792)
    later.insert_text(
        (72, 80),
        "Question 8.4. Use the binomial distribution displayed in Question 11.3.1.",
    )
    later.insert_text((72, 110), "token-cites-distribution")
    document.save(pdf)
    document.close()

    index = index_textbook(
        pdf,
        BookConfig(name="larsen", numbering="triple", default_role="question"),
        use_cache=False,
    )
    question = resolve_refs(parse_refs("Question 11.3.1").refs, index)[0]
    assert question.status == "resolved"
    assert question.match is not None
    assert question.match.role == "question"
    assert question.match.numbers == ("11", "3", "1")
    assert "token-left-question" in question.match.text
    assert "token-right-question" not in question.match.text
    row = next(line for line in question.match.text.splitlines() if "0.125" in line)
    cells = [cell.strip() for cell in row.split("|")]
    assert cells[0] == "0"
    assert "0.125" in cells
    assert "0.375" in question.match.text
    assert "token-right-note" not in question.match.text

    other = index.with_role("question", ("11", "3", "2"))
    assert len(other) == 1
    assert "0.125" not in other[0].text
    assert "token-right-question" in other[0].text

    cited = resolve_refs(parse_refs("Question 8.4").refs, index)[0]
    assert cited.status == "resolved"
    assert "token-cites-distribution" in cited.match.text
    attached = _blob(cited)
    assert "0.125" in attached and "0.375" in attached
    assert "token-right-question" not in attached
    assert attached.count("0.125") == 1


def test_local_problem_inlines_the_cited_question_and_its_table(tmp_path) -> None:
    """A local "from the book" citation carries the statement and the table."""
    import pymupdf as fitz

    from hw2tex.config import BookConfig
    from hw2tex.latex import render_latex

    pdf = tmp_path / "nested-book.pdf"
    document = fitz.open()
    page = document.new_page(width=612, height=792)
    page.insert_text((72, 80), "Question 3.3")
    page.insert_text((72, 100), "Count the cedar sample marked token-nested-cedar. The rows are in Table 3.3.")
    page.insert_text((72, 140), "Table 3.3")
    page.insert_text((72, 160), "Kind  Count")
    page.insert_text((72, 180), "Sprig  3")
    page.insert_text((72, 200), "Cone  5")
    page.insert_text((72, 240), "Question 4.1 Use Question 4.2 before stopping.")
    page.insert_text((72, 260), "Question 4.2 Use Question 4.1 and then stop.")
    page.insert_text((72, 300), "Theorem 2.1 The closed sum is token-nested-theorem.")
    page.insert_text((72, 320), "Question 5.5 Apply Theorem 2.1 to the marked token-needs-theorem.")
    document.save(pdf)
    document.close()

    index = index_textbook(pdf, BookConfig(default_role="question"), use_cache=False)
    sheet = "\n".join(
        [
            "Course: MATH 154",
            "Homework 4",
            "Due: Tuesday",
            "Chapter 6# 6.1",
            "Problem H-12.",
            "Do Question 3.3(a,b) from the book.",
            "Problem H-13.",
            "Do Question 4.1 from the book.",
            "Problem H-14.",
            "Do Question 9.9 from the book.",
            "Problem H-15.",
            "Do Question 5.5 from the textbook.",
        ]
    )
    parsed = parse_refs(sheet)
    resolved = resolve_refs(parsed.refs, index, local_bodies=parsed.local_bodies)
    by_id = {item.ref.local_id: item for item in resolved if item.status == "local"}

    cedar = by_id["H-12"]
    assert "from the book" not in cedar.local_body
    assert "token-nested-cedar" in _blob(cedar)
    table = next(item for item in cedar.attachments if item.kind == "table")
    assert "Sprig" in table.text and "3" in table.text
    assert "Cone" in table.text and "5" in table.text
    assert missing_statement(cedar.local_body, cedar.attachments) is None

    cycle = by_id["H-13"]
    blob = _blob(cycle)
    assert blob.count("Question 4.1") == 1 or blob.count("Use Question 4.2") == 1
    assert "Use Question 4.2" in blob
    assert "Use Question 4.1" in blob
    assert "from the book" not in cycle.local_body

    missing = by_id["H-14"]
    assert "from the book" not in missing.local_body
    assert any(item.missing and item.numbers == ("9", "9") for item in missing.attachments)
    assert "999" not in _blob(missing)
    assert missing_statement(missing.local_body, missing.attachments) is not None

    theorem = by_id["H-15"]
    assert "from the textbook" not in theorem.local_body
    assert "token-nested-theorem" in _blob(theorem)
    assert "token-needs-theorem" in _blob(theorem)

    tex = render_latex(resolved, parsed=parsed)
    assert "from the book" not in tex
    assert "from the textbook" not in tex
    assert "token-nested-cedar" in tex
    assert "Sprig" in tex and "Cone" in tex
    assert r"\begin{tabular}" in tex
    assert "Question 9.9 is missing." in tex
    assert "Incomplete:" in tex
    assert "token-nested-theorem" in tex


def open_sheet(fixtures) -> str:
    from hw2tex.extract import read_pdf

    return read_pdf(fixtures["figures"]).text
