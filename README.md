# hw2tex

hw2tex turns a homework PDF and a textbook PDF into an Overleaf-ready LaTeX file. It reads citations such as "Section 3.2: 5, 7, 12-15", finds those problems in the textbook, and writes each one out with space for a solution. Extracted math is lossy, so the file keeps a crop of the original problem next to the text.

## Usage

Install the tool from this repository in a clean project:

```bash
uv add "git+https://github.com/two-twentyseven/hw2tex.git"
```

Point it at a homework sheet and a textbook. The command writes `out/main.tex` and `out/figures/` for upload to Overleaf:

```bash
hw2tex homework.pdf textbook.pdf -o out/
```

Print the references it found, and where each one landed in the book, without writing files:

```bash
hw2tex homework.pdf textbook.pdf --dry-run
```

Pass a TOML file when the book numbers problems differently from the defaults, and shift printed page numbers when they do not match the PDF page index:

```bash
hw2tex homework.pdf textbook.pdf --config book.toml --page-offset 12 -o out/ --zip
```

`--zip` also writes `out.zip` for Overleaf. `--no-images` skips the problem crops. The default keeps the crops.

## Synthetic fixtures

`scripts/make_stress_fixtures.py` builds a small fake textbook and homework sheet under `fixtures/stress/`. Those PDFs are original generated pages, not a published book. Use them to try the parser and indexer:

```bash
uv run python scripts/make_stress_fixtures.py
uv run hw2tex fixtures/stress/homework.pdf fixtures/stress/textbook.pdf -o out/ --dry-run
```

## Limitations

PDF text extraction garbles mathematics. The `.tex` file is a draft to edit, not a claim that the math is correct. Scanned books have no text layer, and the tool stops instead of running OCR. Unusual numbering schemes need a config file.
