"""Write original synthetic PDFs for the hw2tex stress ladder.

The pages imitate OpenStax-style labels (Example, Try It, Section Exercise,
Review Exercise) with sentences written for these tests. Nothing here is
copied from a textbook.

Run: python scripts/make_stress_fixtures.py
"""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

ROOT = Path(__file__).resolve().parents[1]
STRESS_DIR = ROOT / "fixtures" / "stress"
TEXTBOOK_PDF = STRESS_DIR / "textbook.pdf"
HOMEWORK_PDF = STRESS_DIR / "homework.pdf"
SCANNED_PDF = STRESS_DIR / "scanned_book.pdf"

# Distinctive sentences. Digits are spelled out so "one" is not a prefix of "ten".
EXAMPLE_9_1_1 = "The example walks through apples and addition."
TRYIT_9_1_1 = "The try-it practices bananas and subtraction."
EXERCISE_9_1_1 = "The exercise set asks about cherries and multiplication."
EXERCISE_9_1_10 = "The later exercise asks about dates and division."
REVIEW_9_1_1 = "The review set asks about elderberries and exponents."
SECTION_9_1_1 = "The section set asks about figs and fractions."

THEOREM_2_1 = "The mean of a finite set is the sum divided by the count."
THEOREM_2_1_1 = "A one-step corollary tightens that mean bound by one half."
THEOREM_2_10 = "The variance equals the second moment minus the square of the mean."
FIGURE_1_21 = "A scatter plot of height against age for twenty students."
TABLE_4_2 = "Student scores are 70, 80, and 90."

HALL_THEOREM = (
    "A bipartite graph has a matching of one part exactly when every subset "
    "has enough neighbors."
)
HALL_SECTION = (
    "This section discusses classroom seating charts and is only a heading plus prose."
)
LEMMA_BOUNDARY = "A matching cannot cover more vertices than the smaller part."

PROBLEM_4_2_7 = "The relation marker is alpha-reflex."
PROBLEM_4_2_8 = "Marker beta-class."
SENTINEL_ZEBRA = "Marker sentinel-zebra."
DEFINITION_4_5 = "A relation is reflexive when every element relates to itself."
DEFINITION_4_50 = "Decoy definition forty-five-zero should stay unused."

FIGURE_7_8 = "A bar chart of quarterly rainfall in the coastal city."
TABLE_7_9 = "Quarter rainfall in millimeters is 12, 40, 18, and 7."
SENTINEL_KALEIDOSCOPE = "Marker sentinel-kaleidoscope."
FILLER_FENCES = "Filler problem about painting fences."
FILLER_ORIGAMI = "Filler problem about origami cranes."

_NUMBER_WORDS = [
    "",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
    "twenty",
    "twentyone",
]


def exercise_9_1_body(number: int) -> str:
    """Body sentence for Exercise 9.1.number. 1 and 10 are the close-name pair."""
    if number == 1:
        return EXERCISE_9_1_1
    if number == 10:
        return EXERCISE_9_1_10
    word = _NUMBER_WORDS[number]
    return f"This item asks for code {word} only."


def odd_exercise_phrase(number: int) -> str:
    """Phrase that must appear when odd problems 1 through 21 are expanded."""
    if number % 2 == 0:
        raise ValueError(f"{number} is even")
    return exercise_9_1_body(number)


EVEN_EXERCISE_PHRASES = [exercise_9_1_body(n) for n in range(2, 22, 2)]

# Homework lines, one citation per line. The sheet is synthetic.
HOMEWORK_LINES = [
    "9.1.1",
    "Example 9.1.1",
    "Try It 9.1.1",
    "Exercise 9.1.1",
    "odd problems in 9.1, 1-21",
    "Review Exercise 9.1.1",
    "Section Exercise 9.1.1",
    "Exercise 3.4.2",
    "Exercise 2.3.5",
    "Exercise 4.2.8",
    "Exercise 7.4.3",
]


class _PageWriter:
    """Simple top-to-bottom text writer with explicit page breaks."""

    def __init__(self, doc: fitz.Document) -> None:
        self.doc = doc
        self.page: fitz.Page | None = None
        self.y = 72.0
        self.left = 72.0
        self.bottom = 740.0
        self.leading = 14.0
        self._new_page()

    def _new_page(self) -> None:
        self.page = self.doc.new_page()
        self.y = 72.0

    def new_page(self) -> None:
        self._new_page()

    def page_number(self) -> int:
        """1-based PDF page number of the page currently being written."""
        assert self.page is not None
        return self.page.number + 1

    def blank(self, extra: float = 8.0) -> None:
        self.y += extra
        if self.y > self.bottom:
            self._new_page()

    def lines(self, text: str, size: float = 11, gap: float | None = None) -> None:
        assert self.page is not None
        step = self.leading if gap is None else gap
        for line in _wrap(text):
            if self.y + step > self.bottom:
                self._new_page()
                assert self.page is not None
            self.page.insert_text(
                (self.left, self.y),
                line,
                fontsize=size,
                fontname="helv",
            )
            self.y += step

    def block(self, label: str, body: str) -> None:
        self.lines(label, size=12, gap=16)
        self.lines(body, size=11)
        self.blank(12)


def _wrap(text: str, width: int = 78) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if len(trial) > width:
            lines.append(current)
            current = word
        else:
            current = trial
    lines.append(current)
    return lines


def _add_section_9_1(writer: _PageWriter) -> None:
    writer.lines("Chapter 9 Equations", size=16, gap=22)
    writer.blank()
    writer.lines("9.1 Properties of Equality", size=14, gap=20)
    writer.blank()
    writer.block("Example 9.1.1", EXAMPLE_9_1_1)
    writer.block("Try It 9.1.1", TRYIT_9_1_1)
    writer.lines("Exercises", size=13, gap=18)
    writer.blank(6)
    for number in range(1, 22):
        writer.block(f"Exercise 9.1.{number}", exercise_9_1_body(number))
    writer.lines("Review Exercises", size=13, gap=18)
    writer.blank(6)
    writer.block("Review Exercise 9.1.1", REVIEW_9_1_1)
    writer.lines("Section Exercises", size=13, gap=18)
    writer.blank(6)
    writer.block("Section Exercise 9.1.1", SECTION_9_1_1)


def build_textbook(path: Path) -> dict[str, int]:
    """Create the fake book. Returned map records 1-based pages of key labels."""
    doc = fitz.open()
    writer = _PageWriter(doc)
    pages: dict[str, int] = {}

    writer.lines("Chapter 1 Charts", size=16, gap=22)
    writer.blank()
    writer.lines("1.2 Displays", size=14, gap=20)
    writer.blank()
    pages["Figure 1.21"] = writer.page_number()
    writer.block("Figure 1.21", FIGURE_1_21)

    writer.new_page()
    writer.lines("Chapter 2 Theorems", size=16, gap=22)
    writer.blank()
    writer.lines("2.1 Basic Theorems", size=14, gap=20)
    writer.blank()
    pages["Theorem 2.1"] = writer.page_number()
    writer.block("Theorem 2.1", THEOREM_2_1)
    pages["Theorem 2.1.1"] = writer.page_number()
    writer.block("Theorem 2.1.1", THEOREM_2_1_1)
    pages["Theorem 2.10"] = writer.page_number()
    writer.block("Theorem 2.10", THEOREM_2_10)

    writer.new_page()
    writer.lines("2.3 Justifications", size=14, gap=20)
    writer.blank()
    pages["Exercise 2.3.5"] = writer.page_number()
    writer.block(
        "Exercise 2.3.5",
        "Justify the claim with Theorem 2.1 and Hall's Theorem only.",
    )

    writer.new_page()
    writer.lines("Chapter 3 Applications", size=16, gap=22)
    writer.blank()
    writer.lines("3.4 Combined Sources", size=14, gap=20)
    writer.blank()
    writer.block("Exercise 3.4.1", FILLER_FENCES)
    pages["Exercise 3.4.2"] = writer.page_number()
    writer.block(
        "Exercise 3.4.2",
        "Use Theorem 2.1, Figure 1.21, and the data table Table 4.2 "
        "to estimate the class average.",
    )
    writer.block("Exercise 3.4.3", FILLER_ORIGAMI)

    writer.new_page()
    writer.lines("Chapter 4 Relations", size=16, gap=22)
    writer.blank()
    writer.lines("4.1 Collected Data", size=14, gap=20)
    writer.blank()
    pages["Table 4.2"] = writer.page_number()
    writer.block("Table 4.2", TABLE_4_2)

    writer.new_page()
    writer.lines("4.2 Citing Problems", size=14, gap=20)
    writer.blank()
    pages["Exercise 4.2.7"] = writer.page_number()
    writer.block(
        "Exercise 4.2.7",
        f"Apply Definition 4.5 and also see Exercise 4.2.8. {PROBLEM_4_2_7}",
    )
    pages["Exercise 4.2.8"] = writer.page_number()
    writer.block(
        "Exercise 4.2.8",
        f"(a) See Exercise 4.2.7 before classifying the pair. "
        f"(b) State the classification in one sentence. {PROBLEM_4_2_8}",
    )
    writer.block(
        "Exercise 4.2.9",
        f"Count the unrelated zebras. {SENTINEL_ZEBRA}",
    )

    writer.new_page()
    writer.lines("4.5 Definitions", size=14, gap=20)
    writer.blank()
    pages["Definition 4.5"] = writer.page_number()
    writer.block("Definition 4.5", DEFINITION_4_5)
    writer.block("Definition 4.50", DEFINITION_4_50)

    writer.new_page()
    writer.lines("Chapter 5 Matchings", size=16, gap=22)
    writer.blank()
    writer.lines("5.1 Matching Results", size=14, gap=20)
    writer.blank()
    pages["Hall's Theorem"] = writer.page_number()
    writer.block("Theorem 5.11 (Hall's Theorem)", HALL_THEOREM)
    writer.block("Lemma 5.3", LEMMA_BOUNDARY)
    writer.blank(8)
    pages["5.2 Hall's Theorem"] = writer.page_number()
    writer.lines("5.2 Hall's Theorem", size=14, gap=20)
    writer.blank(4)
    writer.lines(HALL_SECTION)
    writer.blank()

    writer.new_page()
    writer.lines("Chapter 7 Displays", size=16, gap=22)
    writer.blank()
    writer.lines("7.4 Rainfall", size=14, gap=20)
    writer.blank()
    pages["Exercise 7.4.3"] = writer.page_number()
    writer.block(
        "Exercise 7.4.3",
        "Interpret Figure 7.8 and Table 7.9 for the coastal city.",
    )
    pages["Exercise 7.4.4"] = writer.page_number()
    writer.block(
        "Exercise 7.4.4",
        f"Neighbor item that names neither the figure nor the table. {SENTINEL_KALEIDOSCOPE}",
    )

    # The named figure and table start on the following page, after another problem.
    writer.new_page()
    pages["Figure 7.8"] = writer.page_number()
    writer.block("Figure 7.8", FIGURE_7_8)
    pages["Table 7.9"] = writer.page_number()
    writer.block("Table 7.9", TABLE_7_9)

    writer.new_page()
    pages["9.1"] = writer.page_number()
    _add_section_9_1(writer)

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    doc.close()
    return pages


def build_homework(path: Path) -> None:
    """One fake homework sheet. Each citation is its own line."""
    doc = fitz.open()
    writer = _PageWriter(doc)
    writer.lines("Synthetic Homework 2", size=16, gap=22)
    writer.lines("Course: Synthetic Algebra", size=12, gap=16)
    writer.lines("Due: Friday", size=12, gap=16)
    writer.blank(10)
    writer.lines("Write up each of the following.", size=11)
    writer.blank(8)
    for line in HOMEWORK_LINES:
        writer.lines(line, size=12, gap=18)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    doc.close()


def build_scanned_book(path: Path) -> None:
    """A PDF whose pages are drawings and an embedded image, with no text layer."""
    doc = fitz.open()
    page = doc.new_page()
    page.draw_rect(
        fitz.Rect(72, 72, 540, 700),
        color=(0, 0, 0),
        fill=(0.93, 0.93, 0.88),
        width=1.5,
    )
    page.draw_line(fitz.Point(90, 120), fitz.Point(500, 120), color=(0.1, 0.1, 0.4), width=2)
    page.draw_circle(fitz.Point(200, 300), 40, color=(0.6, 0.1, 0.1), fill=(0.8, 0.3, 0.3))

    pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 240, 60), 0)
    pixmap.clear_with(255)
    for x in range(0, 240, 4):
        for y in range(20, 40):
            pixmap.set_pixel(x, y, (20, 20, 120))
    page.insert_image(fitz.Rect(90, 400, 450, 520), pixmap=pixmap)

    second = doc.new_page()
    second.draw_rect(
        fitz.Rect(100, 100, 400, 500),
        color=(0, 0, 0),
        fill=(0.2, 0.25, 0.55),
        width=1,
    )

    for drawn in doc:
        if drawn.get_text("text").strip():
            raise RuntimeError(f"scanned fixture gained a text layer on page {drawn.number}")

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    doc.close()


def generate(directory: Path | None = None) -> dict[str, Path]:
    """Write textbook.pdf, homework.pdf, and scanned_book.pdf. Return those paths."""
    out = directory if directory is not None else STRESS_DIR
    out.mkdir(parents=True, exist_ok=True)
    textbook = out / "textbook.pdf"
    homework = out / "homework.pdf"
    scanned = out / "scanned_book.pdf"
    pages = build_textbook(textbook)
    build_homework(homework)
    build_scanned_book(scanned)
    _check_layout(textbook, scanned, pages)
    return {"textbook": textbook, "homework": homework, "scanned": scanned}


def _check_layout(textbook: Path, scanned: Path, pages: dict[str, int]) -> None:
    if pages["Figure 7.8"] <= pages["Exercise 7.4.3"]:
        raise RuntimeError("Figure 7.8 must sit on a later page than Exercise 7.4.3")
    if pages["Table 7.9"] <= pages["Exercise 7.4.3"]:
        raise RuntimeError("Table 7.9 must sit on a later page than Exercise 7.4.3")
    if pages["Figure 7.8"] != pages["Table 7.9"]:
        raise RuntimeError("Figure 7.8 and Table 7.9 should share the next page")
    if pages["Exercise 7.4.4"] != pages["Exercise 7.4.3"]:
        raise RuntimeError("the neighbor problem should stay on the question page")

    doc = fitz.open(textbook)
    text = " ".join(" ".join(page.get_text("text").split()) for page in doc)
    doc.close()
    required = [
        EXAMPLE_9_1_1,
        TRYIT_9_1_1,
        EXERCISE_9_1_1,
        EXERCISE_9_1_10,
        REVIEW_9_1_1,
        SECTION_9_1_1,
        THEOREM_2_1,
        THEOREM_2_1_1,
        THEOREM_2_10,
        FIGURE_1_21,
        TABLE_4_2,
        HALL_THEOREM,
        HALL_SECTION,
        DEFINITION_4_5,
        FIGURE_7_8,
        TABLE_7_9,
        "Exercise 9.1.21",
        "Exercise 4.2.8",
        "Theorem 5.11 (Hall's Theorem)",
        "5.2 Hall's Theorem",
    ]
    missing = [phrase for phrase in required if phrase not in text]
    if missing:
        raise RuntimeError(f"textbook is missing phrases: {missing}")

    scanned_doc = fitz.open(scanned)
    scanned_text = "".join(page.get_text("text") for page in scanned_doc).strip()
    scanned_doc.close()
    if scanned_text:
        raise RuntimeError("scanned book unexpectedly has a text layer")


def main() -> None:
    paths = generate()
    for name, path in paths.items():
        print(f"{name}: {path}")


if __name__ == "__main__":
    main()
