"""Build ten synthetic homework/textbook PDFs and render Overleaf output.

Original sentences only. Nothing here is copied from a textbook or from Downloads.
Case 10 is a drawing with no text layer and is not rendered.

    python scripts/make_cases.py
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pymupdf as fitz

from hw2tex.config import BookConfig, load_config
from hw2tex.extract import NoTextLayerError, read_pdf
from hw2tex.index import index_textbook
from hw2tex.latex import render_latex
from hw2tex.refs import parse_refs
from hw2tex.resolve import resolve_refs

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures" / "cases"
EXAMPLES = ROOT / "examples" / "tex"
CONFIGS = ROOT / "configs"

# Tokens are original markers so a test can see which object was copied.
ORCHARD = "orchard weights from the north row"
# Grams for five north-row trees. The sheet must print these, not a placeholder.
ORCHARD_WEIGHTS = (
    ("Tree", "Grams"),
    ("Alder", "418"),
    ("Birch", "386"),
    ("Cedar", "407"),
    ("Dogwood", "452"),
    ("Elm", "429"),
)
MINT = "different mint on the example coin"
SEVENTEEN = "token-larsen-seventeen"
FENCE = "fence posts along the service road"
CEDAR = {
    1: "token-cedar-one",
    6: "token-cedar-six",
    8: "token-cedar-eight",
    10: "token-cedar-ten",
    18: "token-cedar-eighteen",
}
NESTED = "token-nested-path"
SCRAP = "scrap paper beside the matching"
BAYES = "token-bayes-margin"
DECOY_17 = "token-decoy-seventeen"
PLAIN_47 = "token-section-four-seven"
LEAF_ONE_Q = "token-leaf-one-question"
LEAF_ONE_EX = "token-leaf-one-example"
LEAF_ONE_DRILL = "token-leaf-one-exercise"
LEAF_TEN = "token-leaf-ten-only"
LEAF_TEN_EX = "token-leaf-ten-example"
ODD = {n: f"token-odd-4-2-{n}" for n in (1, 3, 5, 7, 9)}
EVEN = {n: f"token-even-4-2-{n}" for n in (2, 4, 6, 8)}
EXAMPLE_ODD = "token-example-4-2-1"
REVIEW = "token-review-harbor"
SECTION = "token-section-harbor"
PLAIN_EX = "token-plain-harbor"
REVIEW_20 = "token-review-twenty"
KILN_Q = "estimate the kiln temperature"
KILN_TH = "token-kiln-theorem"
KILN_20 = "token-kiln-twenty"
KILN_FIG = "token-kiln-figure"
FIG_80 = "token-figure-eighty"
KILN_TAB = "token-kiln-table"
TAB_10 = "token-table-ten"
SUM = "token-sum-closed"
LATER = "token-later-result"
HALF = "token-half-step"
TENTH = "token-tenth-theorem"
CHAIN_OUTER = "token-chain-outer"
CHAIN_INNER = "token-chain-inner"
CHAIN_STOP = "token-chain-stop"
REFLEX = "token-reflex-self"
DECOY_50 = "token-decoy-fifty"
SCAN_BAIT = "token-scan-bait"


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

    def line(self, text: str, size: float = 11, gap: float = 16) -> None:
        assert self.page is not None
        if self.y + gap > self.bottom:
            self._new_page()
            assert self.page is not None
        self.page.insert_text((self.left, self.y), text, fontsize=size, fontname="helv")
        self.y += gap

    def block(self, label: str, body: str) -> None:
        self.line(label, size=12, gap=16)
        self.line(body, size=11, gap=14)
        self.y += 8

    def sketch(self) -> None:
        assert self.page is not None
        rect = fitz.Rect(self.left, self.y, self.left + 140, self.y + 56)
        self.page.draw_rect(rect, color=(0.1, 0.2, 0.45), fill=(0.55, 0.7, 0.9), width=1.2)
        self.y = rect.y1 + 12

    def table(self) -> None:
        assert self.page is not None
        rows = [("Ore", "Heat"), ("Loam", "10"), ("Slag", "14")]
        self.grid(rows)

    def grid(self, rows: list[tuple[str, str]] | tuple[tuple[str, str], ...]) -> None:
        """One text line per row, so the index can keep the cells for booktabs."""
        assert self.page is not None
        col_w = 110.0
        row_h = 18.0
        origin_x = self.left
        origin_y = self.y
        for row_index, row in enumerate(rows):
            y0 = origin_y + row_index * row_h
            for col_index in range(2):
                rect = fitz.Rect(
                    origin_x + col_index * col_w,
                    y0,
                    origin_x + (col_index + 1) * col_w,
                    y0 + row_h,
                )
                self.page.draw_rect(rect, color=(0, 0, 0), width=0.7)
            self.page.insert_text(
                (origin_x + 4, y0 + row_h - 5),
                f"{row[0]}  {row[1]}",
                fontsize=10,
                fontname="helv",
            )
        self.y = origin_y + row_h * len(rows) + 12


def _save(doc: fitz.Document, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    doc.close()


def _sheet(path: Path, title: str, course: str, due: str, lines: list[str]) -> None:
    doc = fitz.open()
    writer = _Writer(doc)
    writer.line(title, size=16, gap=22)
    writer.line(f"Course: {course}", size=12, gap=16)
    writer.line(f"Due: {due}", size=12, gap=16)
    writer.y += 8
    for line in lines:
        writer.line(line, size=12, gap=18)
    _save(doc, path)


def _book() -> tuple[fitz.Document, _Writer]:
    doc = fitz.open()
    return doc, _Writer(doc)


def build_case_01(directory: Path) -> str:
    """Larsen question numbers, plus a relevant-sections line that is not a citation."""
    doc, writer = _book()
    for index in range(11):
        if index:
            writer.new_page()
        writer.line(f"Front matter folio {index + 1}", size=12)
    writer.new_page()
    writer.line("Chapter 10 Inference", size=16, gap=22)
    writer.line("Question 10.2.7", size=12, gap=16)
    writer.line(
        "A grower claims the typical apple on the north row is heavier than 400 grams.",
        size=11,
        gap=14,
    )
    writer.line(f"Use the {ORCHARD} recorded in Table 10.2.", size=11, gap=14)
    writer.line("(a) Find the median of those weights.", size=11, gap=14)
    writer.line("(b) Find the range of those same weights.", size=11, gap=14)
    writer.y += 8
    writer.line("Table 10.2", size=12, gap=16)
    writer.grid(ORCHARD_WEIGHTS)
    writer.new_page()
    writer.block("Example 10.2.7", f"The worked example uses a {MINT}.")
    writer.block("Question 10.2.17", f"A later drill uses {SEVENTEEN} and is not 10.2.7.")
    writer.block("Question 6.2.1", f"This unused drill counts {FENCE}.")
    book = directory / "textbook.pdf"
    _save(doc, book)
    printed = next(
        page.printed_page
        for page in read_pdf(book, page_offset=11).pages
        if ORCHARD in page.text
    )
    _sheet(
        directory / "homework.pdf",
        "Homework Larsen sheet",
        "STAT 410",
        "Monday",
        [
            f"Larsen and Marx page {printed}, question 10.2.7. Do (a) and (b) only.",
            "Relevant sections in textbook by Larsen and Marx: 6.2, 6.3, 6.4.",
        ],
    )
    return (
        f"case-01: Larsen triple questions; page {printed} question 10.2.7 (a,b) "
        "with Table 10.2, relevant sections 6.2 6.3 6.4"
    )


def _question_table(
    writer: _Writer,
    label: str,
    sentence: str,
    table: str,
    rows: tuple[tuple[str, str], ...],
) -> None:
    """A question that names a table, then that table's cells."""
    writer.line(label, size=12, gap=16)
    writer.line(sentence, size=11, gap=14)
    writer.line(table, size=12, gap=16)
    writer.grid(rows)
    writer.y += 8


def build_case_02(directory: Path) -> str:
    """Verstraete Chapter N# items, one local H problem, and a nested book question."""
    samples = {
        1: (("Kind", "Count"), ("Sprig", "3"), ("Cone", "5")),
        6: (("Kind", "Count"), ("Plank", "8"), ("Bark", "2")),
        8: (("Kind", "Count"), ("Sap", "4"), ("Root", "6")),
        18: (("Kind", "Count"), ("Knot", "7"), ("Ring", "1")),
    }
    doc, writer = _book()
    writer.line("Chapter 6 Counting", size=16, gap=22)
    for number in (1, 6, 8, 10, 18):
        if number == 10:
            writer.block(
                f"Question 6.{number}",
                f"Count the cedar sample marked {CEDAR[number]}.",
            )
            continue
        _question_table(
            writer,
            f"Question 6.{number}",
            f"Count the cedar sample marked {CEDAR[number]}. The rows are in Table 6.{number}.",
            f"Table 6.{number}",
            samples[number],
        )
    writer.new_page()
    writer.line("Chapter 3 Paths", size=16, gap=22)
    _question_table(
        writer,
        "Question 3.3",
        f"Walk the nested path marked {NESTED}. The matching is Table 3.3.",
        "Table 3.3",
        (("Seat", "Partner"), ("Ada", "Bo"), ("Cy", "Dee")),
    )
    _save(doc, directory / "textbook.pdf")
    _sheet(
        directory / "homework.pdf",
        "Homework Verstraete sheet",
        "MATH 154",
        "Tuesday",
        [
            "Chapter 6# 6.1, 6.6(a,b), 6.8(a), 6.18*.",
            "Problem H-12.",
            "Do Question 3.3(a,b) from the book.",
            f"Sketch the spare matching on {SCRAP}.",
            "Seat | Partner",
            "Ada | Bo",
            "Cy | Dee",
        ],
    )
    return "case-02: Verstraete chapter questions; Chapter 6# 6.1 6.6(a,b) 6.8(a) 6.18, Problem H-12, Question 3.3"


def build_case_03(directory: Path) -> str:
    """ISLR conceptual exercise, with a same-number plain exercise nearby."""
    doc, writer = _book()
    writer.line("Chapter 4 Classifiers", size=16, gap=22)
    writer.line("Conceptual Exercises", size=14, gap=18)
    writer.line("Conceptual Exercise 7", size=12, gap=16)
    writer.line(
        f"Locate the boundary marked {BAYES}. The points are in Table 4.7 and the curve is Figure 4.7.",
        size=11,
        gap=14,
    )
    writer.line("Table 4.7", size=12, gap=16)
    writer.grid((("x", "y"), ("0.25", "1.75"), ("2.5", "0.5")))
    writer.line("Figure 4.7", size=12, gap=16)
    writer.line(f"Boundary curve {BAYES}.", size=11, gap=14)
    writer.sketch()
    writer.y += 8
    writer.block("Conceptual Exercise 17", f"Decoy item marked {DECOY_17}.")
    writer.block("Exercise 4.7", f"Plain drill marked {PLAIN_47}.")
    _save(doc, directory / "textbook.pdf")
    _sheet(
        directory / "homework.pdf",
        "Homework ISLR concepts",
        "STAT 432",
        "Wednesday",
        ["(Ch. 4 conceptual exercise 7)"],
    )
    return "case-03: ISLR conceptual; (Ch. 4 conceptual exercise 7)"


def build_case_04(directory: Path) -> str:
    """Bare 9.1.1 versus Example 9.1.1 and the longer label 9.1.10."""
    doc, writer = _book()
    writer.line("Chapter 9 Labels", size=16, gap=22)
    writer.line("9.1 Shared Numbers", size=14, gap=18)
    _question_table(
        writer,
        "Example 9.1.1",
        f"The worked mean uses the readings marked {LEAF_ONE_EX}. The readings are in Table 9.2.",
        "Table 9.2",
        (("Reading", "Value"), ("North", "15"), ("East", "27"), ("West", "19")),
    )
    _question_table(
        writer,
        "Question 9.1.1",
        f"Find the median of the readings marked {LEAF_ONE_Q}. The readings are in Table 9.1.",
        "Table 9.1",
        (("Reading", "Value"), ("North", "64"), ("East", "70"), ("West", "58")),
    )
    writer.block("Exercise 9.1.1", f"Plain drill marked {LEAF_ONE_DRILL}.")
    _question_table(
        writer,
        "Exercise 9.1.10",
        f"Find the median of the tenth list marked {LEAF_TEN}. The readings are in Table 9.10.",
        "Table 9.10",
        (("Reading", "Value"), ("North", "81"), ("East", "44"), ("West", "63")),
    )
    writer.block("Example 9.1.10", f"Tenth example marked {LEAF_TEN_EX}.")
    _save(doc, directory / "textbook.pdf")
    _sheet(
        directory / "homework.pdf",
        "Homework Bare labels",
        "MATH 201",
        "Thursday",
        ["9.1.1", "Example 9.1.1", "9.1.10"],
    )
    return "case-04: bare triple versus example; 9.1.1, Example 9.1.1, 9.1.10"


def build_case_05(directory: Path) -> str:
    """Odd problems only; even items and an example share the section."""
    doc, writer = _book()
    writer.line("Chapter 4 Series", size=16, gap=22)
    writer.line("4.2 Partial Sums", size=14, gap=18)
    writer.block("Example 4.2.1", f"Worked sum marked {EXAMPLE_ODD}.")
    odd_values = {1: ("13", "29"), 3: ("17", "31"), 5: ("19", "37"), 7: ("23", "41"), 9: ("43", "47")}
    for number in range(1, 10):
        if number % 2:
            left, right = odd_values[number]
            _question_table(
                writer,
                f"Question 4.2.{number}",
                f"Add the two readings marked {ODD[number]}. The readings are in Table 4.{20 + number}.",
                f"Table 4.{20 + number}",
                (("Label", "Value"), ("One", left), ("Two", right)),
            )
        else:
            writer.block(
                f"Question 4.2.{number}",
                f"Even item {number} marked {EVEN[number]}.",
            )
    _save(doc, directory / "textbook.pdf")
    _sheet(
        directory / "homework.pdf",
        "Homework Odd problems",
        "MATH 310",
        "Friday",
        ["odd problems in 4.2, 1-9"],
    )
    return "case-05: odd problems; odd problems in 4.2, 1-9"


def build_case_06(directory: Path) -> str:
    """Review exercise and section exercise with the same number."""
    doc, writer = _book()
    writer.line("Chapter 8 Review Sets", size=16, gap=22)
    _question_table(
        writer,
        "Review Exercise 8.3.2",
        f"Count the open berths marked {REVIEW}. The berths are in Table 8.32.",
        "Table 8.32",
        (("Berth", "Boats"), ("North", "51"), ("South", "52")),
    )
    _question_table(
        writer,
        "Section Exercise 8.3.2",
        f"Count the open berths marked {SECTION}. The berths are in Table 8.33.",
        "Table 8.33",
        (("Berth", "Boats"), ("East", "61"), ("West", "62")),
    )
    writer.block("Exercise 8.3.2", f"Harbor plain drill marked {PLAIN_EX}.")
    writer.block("Review Exercise 8.3.20", f"Later review marked {REVIEW_20}.")
    _save(doc, directory / "textbook.pdf")
    _sheet(
        directory / "homework.pdf",
        "Homework Review sets",
        "MATH 320",
        "Monday",
        ["Review Exercise 8.3.2", "Section Exercise 8.3.2"],
    )
    return "case-06: review versus section; Review Exercise 8.3.2, Section Exercise 8.3.2"


def build_case_07(directory: Path) -> str:
    """One exercise names a theorem, a figure, and a table. Longer numbers sit nearby."""
    doc, writer = _book()
    writer.line("Chapter 1 Kilns", size=16, gap=22)
    writer.block(
        "Exercise 1.4.2",
        f"Use Theorem 5.2, Figure 3.8, and Table 6.1 to {KILN_Q}.",
    )
    writer.new_page()
    writer.block("Theorem 5.2", f"Closed kiln identity marked {KILN_TH}.")
    writer.block("Theorem 5.20", f"Unused later identity marked {KILN_20}.")
    writer.block("Figure 3.8", f"Kiln scatter marked {KILN_FIG}.")
    writer.grid((("Minute", "Reading"), ("2", "30"), ("4", "48"), ("6", "61")))
    writer.sketch()
    writer.block("Figure 3.80", f"Unused wide scatter marked {FIG_80}.")
    writer.block("Table 6.1", f"Kiln log marked {KILN_TAB}.")
    writer.table()
    writer.block("Table 6.10", f"Unused log marked {TAB_10}.")
    _save(doc, directory / "textbook.pdf")
    _sheet(
        directory / "homework.pdf",
        "Homework Kiln sources",
        "CHEM 201",
        "Tuesday",
        ["Exercise 1.4.2"],
    )
    return "case-07: theorem figure table; Exercise 1.4.2 names Theorem 5.2, Figure 3.8, Table 6.1"


def build_case_08(directory: Path) -> str:
    """Theorem 2.1 must not pull Theorem 2.2, Theorem 2.1.1, or Theorem 2.10."""
    doc, writer = _book()
    writer.line("Chapter 2 Sums", size=16, gap=22)
    writer.block("Exercise 2.3.4", "Apply Theorem 2.1 and stop before the later results.")
    writer.block(
        "Theorem 2.1",
        f"A finite sum of tokens is {SUM} when every partial sum is again a token.",
    )
    writer.block(
        "Theorem 2.2",
        f"A later sum that adds one extra token is marked {LATER}.",
    )
    writer.block("Theorem 2.1.1", f"Half step marked {HALF}.")
    writer.block("Theorem 2.10", f"Tenth statement marked {TENTH}.")
    _save(doc, directory / "textbook.pdf")
    _sheet(
        directory / "homework.pdf",
        "Homework Close theorems",
        "MATH 240",
        "Wednesday",
        ["Exercise 2.3.4"],
    )
    return "case-08: Theorem 2.1 versus 2.10; Exercise 2.3.4 names Theorem 2.1"


def build_case_09(directory: Path) -> str:
    """Exercise 6.2.8 cites 6.2.7, which cites a definition and cites 6.2.8 back."""
    doc, writer = _book()
    writer.line("Chapter 6 Relations", size=16, gap=22)
    writer.block(
        "Exercise 6.2.7",
        f"Apply Definition 6.5 and also see Exercise 6.2.8. {CHAIN_INNER}",
    )
    writer.block(
        "Exercise 6.2.8",
        f"(a) See Exercise 6.2.7 before sorting the pair. "
        f"(b) State the class in one sentence. {CHAIN_OUTER}",
    )
    writer.block("Exercise 6.2.9", f"Count the unused zebras. {CHAIN_STOP}")
    writer.new_page()
    writer.block("Definition 6.5", f"A relation is reflexive when every element relates to itself. {REFLEX}")
    writer.block("Definition 6.50", f"Decoy definition sixty should stay unused. {DECOY_50}")
    _save(doc, directory / "textbook.pdf")
    _sheet(
        directory / "homework.pdf",
        "Homework Citation chain",
        "MATH 350",
        "Thursday",
        ["Exercise 6.2.8"],
    )
    return "case-09: citation chain; Exercise 6.2.8 sees Exercise 6.2.7 and Definition 6.5, then stops"


def build_case_10(directory: Path) -> str:
    """Scanned textbook: drawings only, so the reader has no text layer."""
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.draw_rect(fitz.Rect(72, 72, 540, 700), color=(0, 0, 0), fill=(0.92, 0.9, 0.84), width=1)
    page.draw_circle(fitz.Point(220, 320), 40, color=(0.5, 0.1, 0.1), fill=(0.8, 0.35, 0.3))
    pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 80, 24), 0)
    pixmap.clear_with(255)
    for x in range(0, 80, 2):
        for y in range(8, 16):
            pixmap.set_pixel(x, y, (20, 20, 120))
    page.insert_image(fitz.Rect(90, 420, 250, 470), pixmap=pixmap)
    if page.get_text("text").strip():
        raise RuntimeError("case 10 textbook gained a text layer")
    book = directory / "textbook.pdf"
    _save(doc, book)
    opened = fitz.open(book)
    extracted = "".join(item.get_text("text") for item in opened).strip()
    opened.close()
    if extracted:
        raise RuntimeError("case 10 textbook text layer is not empty")
    _sheet(
        directory / "homework.pdf",
        "Homework Scanned book",
        "MATH 310",
        "Friday",
        [
            "Question 2.2.2",
            f"Do not invent {SCAN_BAIT} when the book has no text layer.",
        ],
    )
    return "case-10: scanned textbook; Question 2.2.2 not rendered; NoTextLayerError"


BUILDERS = (
    build_case_01,
    build_case_02,
    build_case_03,
    build_case_04,
    build_case_05,
    build_case_06,
    build_case_07,
    build_case_08,
    build_case_09,
    build_case_10,
)

CONFIG_FOR = {
    "case-01": "larsen.toml",
    "case-02": "verstraete.toml",
    "case-03": "islr.toml",
}


def _config_for(case_id: str) -> BookConfig | None:
    name = CONFIG_FOR.get(case_id)
    if name is None:
        return None
    return load_config(CONFIGS / name)


def _brief(resolved: list) -> str:
    resolved_n = sum(item.status == "resolved" for item in resolved)
    local_n = sum(item.status == "local" for item in resolved)
    bad = [item.ref.raw for item in resolved if item.status == "unresolved"]
    parts = [f"{resolved_n} resolved", f"{local_n} local"]
    if bad:
        parts.append("unresolved: " + " | ".join(bad))
    else:
        parts.append("none unresolved")
    return ", ".join(parts)


def render_case(case_id: str, homework: Path, textbook: Path, out: Path) -> str:
    """Parse, index, resolve, and render. Returns a short resolved/not clause."""
    config = _config_for(case_id)
    sheet = read_pdf(homework, page_offset=0)
    if config is None:
        index = index_textbook(textbook, use_cache=False)
    else:
        index = index_textbook(textbook, config, use_cache=False)
    parsed = parse_refs(sheet.text, config)
    resolved = resolve_refs(
        parsed.refs,
        index,
        local_bodies=parsed.local_bodies,
        contexts=getattr(parsed, "contexts", None),
    )
    tex = render_latex(resolved, parsed=parsed)
    out.mkdir(parents=True, exist_ok=True)
    (out / "main.tex").write_text(tex, encoding="utf-8")
    return _brief(resolved)


def build_all(root: Path | None = None) -> dict[str, Path]:
    """Write fixtures, render cases 01-09, and refuse to invent case 10."""
    base = root if root is not None else ROOT
    fixtures = base / "fixtures" / "cases"
    examples = base / "examples" / "tex"
    examples.mkdir(parents=True, exist_ok=True)
    readme: list[str] = []
    for number, builder in enumerate(BUILDERS, start=1):
        case_id = f"case-{number:02d}"
        directory = fixtures / case_id
        directory.mkdir(parents=True, exist_ok=True)
        intro = builder(directory)
        out = examples / case_id
        if out.exists():
            shutil.rmtree(out)
        if case_id == "case-10":
            try:
                index_textbook(directory / "textbook.pdf", use_cache=False)
            except NoTextLayerError:
                readme.append(f"{intro}; not resolved")
                continue
            raise RuntimeError("case 10 textbook was indexed; it should have no text layer")
        clause = render_case(case_id, directory / "homework.pdf", directory / "textbook.pdf", out)
        readme.append(f"{intro}; {clause}")
    (examples / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")
    return {"fixtures": fixtures, "examples": examples}


def main() -> None:
    paths = build_all()
    print(paths["examples"] / "README.md")
    for line in (paths["examples"] / "README.md").read_text(encoding="utf-8").splitlines():
        print(line)


if __name__ == "__main__":
    main()
