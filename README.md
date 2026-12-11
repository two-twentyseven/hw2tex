# hw2tex

hw2tex reads a homework sheet and a textbook PDF, finds the cited problems in the book, and writes an Overleaf-ready LaTeX file. Each problem is copied out with its attached theorems, figures, and tables, plus a blank solution block. The tool uses PyMuPDF on the text layer only, and it does not run OCR or a model.

## Usage

Install the project with uv, then pass the homework PDF and the textbook PDF:

```bash
uv sync
uv run hw2tex HOMEWORK.pdf TEXTBOOK.pdf -o out/ --config configs/larsen.toml
```

That command reads both PDFs, writes `out/main.tex`, and crops figures and tables into `out/figures/`. Open `main.tex` in Overleaf and type solutions into the `solution` environments.

Other options:

```bash
uv run hw2tex HOMEWORK.pdf TEXTBOOK.pdf --dry-run
uv run hw2tex HOMEWORK.pdf TEXTBOOK.pdf -o out/ --page-offset 11 --zip
uv run hw2tex HOMEWORK.pdf TEXTBOOK.pdf -o out/ --no-images
```

`--dry-run` prints every parsed reference and where it was found, and does not write files. `--page-offset` overrides the config value (printed page = 1-based PDF page minus the offset). `--zip` also writes `out.zip`. `--no-images` skips crops.

Generate the synthetic book and sheets used by the tests:

```bash
uv run python scripts/make_fixtures.py
```

Configs in `configs/` describe three numbering styles. `larsen.toml` uses chapter.section.number and a printed-page offset of 11. `verstraete.toml` uses Question c.n and offset 0. `islr.toml` treats conceptual exercises as exercise N inside a chapter.

## How it works

The PDF reader in `hw2tex.extract` opens each file with PyMuPDF and returns text lines with 1-based PDF page numbers, printed page numbers, and bounding boxes. A PDF with no text layer raises `NoTextLayerError`. The indexer turns textbook lines into labeled objects (question, exercise, example, theorem, lemma, definition, corollary, figure, table). The resolver keeps sheet-local problem text, matches an explicit role, and treats a bare number as a question or exercise. It then attaches named theorems, lemmas, and definitions, named figures even from other pages, and tables or drawings that sit inside the problem region.

## Limitations

Math extracted from PDFs is often garbled. The LaTeX file escapes special characters and can include a crop of the original region so you can retype it. Scanned books are rejected. Unusual numbering needs a TOML config. A line that only lists relevant sections is not a list of problems.
