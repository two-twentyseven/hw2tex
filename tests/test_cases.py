"""Ten synthetic homework runs and their Overleaf output."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pymupdf
import pytest

from hw2tex.extract import NoTextLayerError, read_pdf
from hw2tex.index import index_textbook

ROOT = Path(__file__).resolve().parents[1]

TEX_HAS = {
    "case-01": [
        "orchard weights from the north row",
        "10.2.7",
        "heavier than 400 grams",
        r"\begin{tabular}",
        "Alder",
        "418",
        "386",
        "407",
        "452",
        "429",
    ],
    "case-02": [
        "token-cedar-one",
        "token-cedar-six",
        "token-cedar-eight",
        "token-cedar-eighteen",
        "token-nested-path",
        "scrap paper beside the matching",
        "Sprig",
        "Plank",
        "Sap",
        "Knot",
        "Ada",
        "Bo",
        r"\begin{tabular}",
    ],
    "case-03": ["token-bayes-margin", "0.25", "1.75", "2.5", "Boundary curve", r"\begin{tabular}"],
    "case-04": ["token-leaf-one-question", "token-leaf-one-example", "token-leaf-ten-only", "64", "27", "81", r"\begin{tabular}"],
    "case-05": [f"token-odd-4-2-{n}" for n in (1, 3, 5, 7, 9)] + ["13", "17", "19", "23", "43", r"\begin{tabular}"],
    "case-06": ["token-review-harbor", "token-section-harbor", "51", "61", r"\begin{tabular}"],
    "case-07": ["token-kiln-theorem", "token-kiln-figure", "token-kiln-table", "estimate the kiln temperature"],
    "case-08": ["token-sum-closed"],
    "case-09": ["token-chain-outer", "token-chain-inner", "token-reflex-self"],
}

TEX_LACKS = {
    "case-01": [
        "different mint on the example coin",
        "fence posts along the service road",
        "token-larsen-seventeen",
        "Problem not found",
        "page 555-556",
    ],
    "case-02": ["token-cedar-ten"],
    "case-03": ["token-decoy-seventeen", "token-section-four-seven"],
    "case-04": ["token-leaf-one-exercise", "token-leaf-ten-example"],
    "case-05": [f"token-even-4-2-{n}" for n in (2, 4, 6, 8)] + ["token-example-4-2-1"],
    "case-06": ["token-plain-harbor", "token-review-twenty"],
    "case-07": ["token-kiln-twenty", "token-figure-eighty", "token-table-ten"],
    "case-08": ["token-half-step", "token-tenth-theorem"],
    "case-09": ["token-chain-stop", "token-decoy-fifty"],
}

BOOK_HAS = {
    "case-01": ["different mint on the example coin", "fence posts along the service road", "token-larsen-seventeen", "orchard weights from the north row"],
    "case-02": ["token-cedar-ten", "token-cedar-one", "token-nested-path"],
    "case-03": ["token-bayes-margin", "token-decoy-seventeen", "token-section-four-seven"],
    "case-04": ["token-leaf-one-question", "token-leaf-one-example", "token-leaf-one-exercise", "token-leaf-ten-only", "token-leaf-ten-example"],
    "case-05": [f"token-odd-4-2-{n}" for n in (1, 3, 5, 7, 9)] + [f"token-even-4-2-{n}" for n in (2, 4, 6, 8)] + ["token-example-4-2-1"],
    "case-06": ["token-review-harbor", "token-section-harbor", "token-plain-harbor", "token-review-twenty"],
    "case-07": ["token-kiln-theorem", "token-kiln-figure", "token-kiln-table", "token-kiln-twenty", "token-figure-eighty", "token-table-ten"],
    "case-08": ["token-sum-closed", "token-half-step", "token-tenth-theorem"],
    "case-09": ["token-chain-outer", "token-chain-inner", "token-chain-stop", "token-reflex-self", "token-decoy-fifty"],
}


def _load_builder():
    path = ROOT / "scripts" / "make_cases.py"
    spec = importlib.util.spec_from_file_location("make_cases", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> dict[str, Path]:
    # Synthetic runs stay in a temp directory so committed example sheets are left alone.
    root = tmp_path_factory.mktemp("synthetic-cases")
    return _load_builder().build_all(root)


def _pdf_text(path: Path) -> str:
    document = pymupdf.open(path)
    text = "\n".join(page.get_text("text") for page in document)
    document.close()
    return text


def _tex(built: dict[str, Path], case_id: str) -> str:
    return (built["examples"] / case_id / "main.tex").read_text(encoding="utf-8")


@pytest.mark.parametrize("case_id", [f"case-{number:02d}" for number in range(1, 10)])
def test_case_main_tex(built: dict[str, Path], case_id: str) -> None:
    """Each rendered case keeps the cited object and leaves the nearby traps out."""
    path = built["examples"] / case_id / "main.tex"
    assert path.is_file()
    tex = path.read_text(encoding="utf-8")
    assert "\\begin{document}" in tex
    assert "\\end{document}" in tex
    book = _pdf_text(built["fixtures"] / case_id / "textbook.pdf")
    for token in TEX_HAS[case_id]:
        assert token in tex
    for token in TEX_LACKS[case_id]:
        assert token not in tex
    for token in BOOK_HAS[case_id]:
        assert token in book
    assert "token-scan-bait" not in tex
    assert "Incomplete" not in tex
    if case_id == "case-02":
        assert any(line.strip() == r"\sol" for line in tex.splitlines())
    else:
        assert r"\begin{solution}" in tex


def test_case_04_does_not_mix_labels(built: dict[str, Path]) -> None:
    """Bare 9.1.1 is the question. Example 9.1.1 and 9.1.10 stay in their own sections."""
    tex = _tex(built, "case-04")
    blocks = tex.split("\\section*")
    bare = next(block for block in blocks if "token-leaf-one-question" in block)
    example = next(block for block in blocks if "token-leaf-one-example" in block)
    tenth = next(block for block in blocks if "token-leaf-ten-only" in block)
    assert "token-leaf-one-example" not in bare
    assert "token-leaf-ten-only" not in bare
    assert "token-leaf-one-exercise" not in bare
    assert "64" in bare and "70" in bare and "58" in bare
    assert "27" not in bare and "81" not in bare
    assert "token-leaf-one-question" not in example
    assert "15" in example and "27" in example and "19" in example
    assert "64" not in example
    assert "token-leaf-ten-example" not in tenth
    assert "token-leaf-one-question" not in tenth
    assert "81" in tenth and "44" in tenth and "63" in tenth
    assert "64" not in tenth


def test_case_09_chain_stops(built: dict[str, Path]) -> None:
    """The cited exercise, the inner exercise, and the definition appear once."""
    tex = _tex(built, "case-09")
    assert tex.count("token-chain-outer") == 1
    assert tex.count("token-chain-inner") == 1
    assert tex.count("token-reflex-self") == 1
    assert "token-chain-stop" not in tex
    assert "token-decoy-fifty" not in tex


def test_case_10_scanned_textbook_raises(built: dict[str, Path]) -> None:
    """A textbook with no text layer raises, and no fake problem is written."""
    textbook = built["fixtures"] / "case-10" / "textbook.pdf"
    assert textbook.is_file()
    assert _pdf_text(textbook).strip() == ""
    sheet = _pdf_text(built["fixtures"] / "case-10" / "homework.pdf")
    assert "Question 2.2.2" in sheet
    assert "token-scan-bait" in sheet
    with pytest.raises(NoTextLayerError):
        read_pdf(textbook)
    with pytest.raises(NoTextLayerError):
        index_textbook(textbook, use_cache=False)
    assert not (built["examples"] / "case-10" / "main.tex").exists()
    for path in built["examples"].rglob("*"):
        if path.is_file() and path.suffix in {".tex", ".md"}:
            assert "token-scan-bait" not in path.read_text(encoding="utf-8")


def test_readme_has_one_line_per_case(built: dict[str, Path]) -> None:
    """examples/tex/README.md records style, citation, and whether it resolved."""
    lines = (built["examples"] / "README.md").read_text(encoding="utf-8").splitlines()
    assert [line.split(":", 1)[0] for line in lines] == [f"case-{number:02d}" for number in range(1, 11)]
    assert "NoTextLayerError" in lines[-1]
    assert "not resolved" in lines[-1]
    for line in lines[:-1]:
        assert "resolved" in line
