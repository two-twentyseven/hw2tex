"""Write original synthetic PDFs for the hw2tex reader tests.

Nothing here is copied from a textbook or a homework sheet. Run:
    python scripts/make_fixtures.py
"""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"

EXAMPLE_911 = "The example computes the mean of three apples."
QUESTION_911 = "The question asks for the median of three apples."
EXAMPLE_912 = "The example only case draws a histogram of bananas."
THEOREM_21 = "SUMTOKEN closed form for the first integers."
THEOREM_211 = "HALFSTEP token belongs to the dotted subtheorem."
THEOREM_210 = "TENSAPART token belongs to the tenth theorem only."
QUESTION_24 = "Use Theorem 2.1 to evaluate the sum."
FIGURE_121 = "A scatter of points named early in the book."
QUESTION_63 = "See Figure 1.21 and compare the points."
QUESTION_49 = "Count the sides of the shape shown below."
QUESTION_64 = "Daily counts sit in the data table."
TABLE_ADA = "Ada"
SPLIT_BEFORE = "This question starts with coin-before-break."
SPLIT_AFTER = "This question ends with anchor-split."
HALL_THEOREM = (
    "A bipartite graph has a matching of one part exactly when every subset "
    "has enough neighbors."
)
HALL_SECTION = (
    "This section discusses classroom seating charts and is only a heading plus prose."
)
QUESTION_59 = "Count the seats in the room."
QUESTION_54 = "Apply Hall's Theorem to this graph."
QUESTION_1027 = "The triple question asks for the variance of a sample."
EXAMPLE_1027 = "The triple example walks through a coin toss."
QUESTION_33 = "Prove that the cycle of length four is bipartite."
QUESTION_51 = "Count the edges of the path on four vertices."
QUESTION_56 = "Find a matching in the sample graph."
CONCEPT_7 = "The conceptual item asks about the Bayes classifier boundary."
CONCEPT_3 = "The third conceptual item asks about the bias variance tradeoff."


class _Writer:
    def __init__(self, doc: fitz.Document) -> None:
        self.doc = doc
        self.page: fitz.Page | None = None
        self.y = 72.0
        self.left = 72.0
        self.bottom = 740.0
        self._new_page()

    def _new_page(self) -> None:
        self.page = self.doc.new_page(width=612, height=792)
        self.y = 72.0

    def new_page(self) -> None:
        self._new_page()

    def page_number(self) -> int:
        assert self.page is not None
        return self.page.number + 1

    def lines(self, text: str, size: float = 11, gap: float = 16) -> None:
        assert self.page is not None
        for line in _wrap(text):
            if self.y + gap > self.bottom:
                self._new_page()
                assert self.page is not None
            self.page.insert_text((self.left, self.y), line, fontsize=size, fontname="helv")
            self.y += gap

    def block(self, label: str, body: str) -> None:
        self.lines(label, size=12, gap=16)
        self.lines(body, size=11, gap=14)
        self.y += 8

    def sketch(self) -> None:
        assert self.page is not None
        rect = fitz.Rect(self.left, self.y, self.left + 150, self.y + 64)
        self.page.draw_rect(rect, color=(0.1, 0.15, 0.45), fill=(0.25, 0.45, 0.85), width=1.5)
        self.y = rect.y1 + 12

    def swatch(self) -> None:
        assert self.page is not None
        pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 36, 20), 0)
        pixmap.clear_with(255)
        for x in range(36):
            for y in range(20):
                pixmap.set_pixel(x, y, (170, 40, 40))
        rect = fitz.Rect(self.left + 180, self.y - 70, self.left + 250, self.y - 30)
        if rect.y0 < 72:
            rect = fitz.Rect(self.left, self.y, self.left + 70, self.y + 36)
            self.y = rect.y1 + 10
        self.page.insert_image(rect, pixmap=pixmap)

    def table(self) -> None:
        assert self.page is not None
        rows = [("Name", "Score"), ("Ada", "10"), ("Bea", "12")]
        col_w = 90.0
        row_h = 18.0
        origin_x = self.left
        origin_y = self.y
        for row_index, row in enumerate(rows):
            for col_index, cell in enumerate(row):
                rect = fitz.Rect(
                    origin_x + col_index * col_w,
                    origin_y + row_index * row_h,
                    origin_x + (col_index + 1) * col_w,
                    origin_y + (row_index + 1) * row_h,
                )
                self.page.draw_rect(rect, color=(0, 0, 0), width=0.8)
                self.page.insert_text((rect.x0 + 4, rect.y1 - 5), cell, fontsize=10, fontname="helv")
        self.y = origin_y + row_h * len(rows) + 12


def _wrap(text: str, width: int = 90) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines = [words[0]]
    for word in words[1:]:
        trial = f"{lines[-1]} {word}"
        if len(trial) > width:
            lines.append(word)
        else:
            lines[-1] = trial
    return lines


def build_textbook(path: Path) -> None:
    doc = fitz.open()
    writer = _Writer(doc)
    writer.lines("Chapter 1 Charts", size=16, gap=22)
    writer.lines("1.2 Displays", size=14, gap=18)
    writer.block("Figure 1.21", FIGURE_121)
    writer.sketch()

    writer.new_page()
    writer.lines("Chapter 2 Theorems", size=16, gap=22)
    writer.lines("2.1 Basic Theorems", size=14, gap=18)
    writer.block("Theorem 2.1", THEOREM_21)
    writer.block("Theorem 2.1.1", THEOREM_211)
    writer.block("Theorem 2.10", THEOREM_210)
    writer.block("Question 2.4", QUESTION_24)

    writer.new_page()
    writer.lines("Chapter 9 Labels", size=16, gap=22)
    writer.lines("9.1 Same Page", size=14, gap=18)
    writer.block("Example 9.1.1", EXAMPLE_911)
    writer.block("Question 9.1.1", QUESTION_911)
    writer.block("Example 9.1.2", EXAMPLE_912)

    writer.new_page()
    writer.block("Question 4.8", SPLIT_BEFORE)
    writer.new_page()
    writer.lines(SPLIT_AFTER)
    writer.y += 8
    writer.block("Question 4.9", QUESTION_49)
    writer.sketch()
    writer.swatch()

    writer.new_page()
    writer.block("Question 6.3", QUESTION_63)
    writer.block("Question 6.4", QUESTION_64)
    writer.table()

    writer.new_page()
    writer.lines("Chapter 5 Matchings", size=16, gap=22)
    writer.block("Theorem 5.11 (Hall's Theorem)", HALL_THEOREM)
    writer.lines("5.2 Hall's Theorem", size=14, gap=18)
    writer.lines(HALL_SECTION)
    writer.y += 8
    writer.block("Question 5.9", QUESTION_59)
    writer.block("Question 5.4", QUESTION_54)

    writer.new_page()
    writer.block("Question 10.2.7", QUESTION_1027)
    writer.new_page()
    writer.block("Example 10.2.7", EXAMPLE_1027)

    writer.new_page()
    writer.lines("Chapter 3 Graphs", size=16, gap=22)
    writer.block("Question 3.3", QUESTION_33)
    writer.block("Question 5.1", QUESTION_51)
    writer.block("Question 5.6", QUESTION_56)

    writer.new_page()
    writer.lines("Chapter 4 Classification", size=16, gap=22)
    writer.lines("Conceptual Exercises", size=14, gap=18)
    writer.block("Conceptual Exercise 7", CONCEPT_7)
    writer.block("Conceptual Exercise 3", CONCEPT_3)

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    doc.close()


def build_sheet(path: Path, lines: list[str], title: str = "Homework 1") -> None:
    doc = fitz.open()
    writer = _Writer(doc)
    writer.lines(title, size=16, gap=22)
    writer.lines("Course: Synthetic Algebra", size=12, gap=16)
    writer.lines("Due: Friday", size=12, gap=16)
    writer.y += 8
    for line in lines:
        writer.lines(line, size=12, gap=18)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    doc.close()


def build_scanned(path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page()
    page.draw_rect(fitz.Rect(72, 72, 540, 700), color=(0, 0, 0), fill=(0.9, 0.9, 0.85), width=1)
    page.draw_circle(fitz.Point(200, 300), 36, color=(0.6, 0.1, 0.1), fill=(0.8, 0.3, 0.3))
    pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 80, 24), 0)
    pixmap.clear_with(255)
    for x in range(0, 80, 2):
        for y in range(8, 16):
            pixmap.set_pixel(x, y, (20, 20, 120))
    page.insert_image(fitz.Rect(90, 400, 250, 460), pixmap=pixmap)
    if page.get_text("text").strip():
        raise RuntimeError("scanned fixture gained a text layer")
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    doc.close()


def generate(directory: Path | None = None) -> dict[str, Path]:
    """Write the fake book, sheets, and a scanned PDF. Return their paths."""
    out = directory if directory is not None else FIXTURES
    out.mkdir(parents=True, exist_ok=True)
    textbook = out / "textbook.pdf"
    build_textbook(textbook)
    sheets = {
        "larsen": [
            "Larsen and Marx page 488, question 10.2.7. Do (a) and (b) only.",
            "Also page 555-556 for one question.",
            "Relevant sections in textbook by Larsen and Marx: 6.2, 6.3, 6.4.",
        ],
        "verstraete": [
            "Chapter 5# 5.1, 5.6(a,b).",
            "Problems H-701 through H-704.",
            "Problem H-701.",
            "Do Question 3.3(a,b,c,d) from the book.",
            "Explain the matching in words.",
            "Problem H-401.",
            "Compute two plus two and box the integer.",
        ],
        "bare": [
            "9.1.1",
            "9.1.2",
            "Example 9.1.1",
        ],
        "figures": [
            "Question 2.4",
            "Question 6.3",
            "Question 4.9",
            "Question 6.4",
            "Question 5.4",
            "Question 5.9",
        ],
        "islr": [
            "(Ch. 4 conceptual exercise 7)",
            "Conceptual exercise 3",
        ],
        "nonsense": [
            "Question ???",
            "Section banana: 5, 7",
            "Do the problems on page xyz",
            "Exercise 9.1.",
        ],
        "local": [
            "Problem 2.",
            "Show that every even integer is divisible by two.",
        ],
    }
    paths = {"textbook": textbook, "scanned": out / "scanned.pdf"}
    build_scanned(paths["scanned"])
    for name, lines in sheets.items():
        dest = out / f"homework_{name}.pdf"
        build_sheet(dest, lines, title=f"Homework {name}")
        paths[name] = dest
    return paths


def main() -> None:
    paths = generate()
    for name, path in paths.items():
        print(f"{name}: {path}")


if __name__ == "__main__":
    main()
