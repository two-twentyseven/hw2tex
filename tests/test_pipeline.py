"""End-to-end command: both PDFs in, deterministic main.tex out."""

from __future__ import annotations

import time
from pathlib import Path

import pymupdf as fitz

from hw2tex.cli import main


def test_pipeline_writes_byte_identical_tex(fixtures, tmp_path: Path) -> None:
    homework = Path(fixtures["bare"]).resolve()
    textbook = Path(fixtures["textbook"]).resolve()
    out = tmp_path / "out"
    args = [str(homework), str(textbook), "-o", str(out)]
    opens: list[str] = []
    real_open = fitz.open

    def counting_open(*call_args, **call_kwargs):
        if len(call_args) == 1 and isinstance(call_args[0], (str, Path)):
            opens.append(str(Path(call_args[0]).expanduser().resolve()))
        return real_open(*call_args, **call_kwargs)

    fitz.open = counting_open
    try:
        started = time.perf_counter()
        assert main(args) == 0
        elapsed = time.perf_counter() - started
        first = (out / "main.tex").read_bytes()
        assert first
        assert br"\documentclass[11pt]{article}" in first
        split = len(opens)
        assert main(args) == 0
        second = (out / "main.tex").read_bytes()
    finally:
        fitz.open = real_open

    print(f"hw2tex pipeline finished in {elapsed:.3f}s")
    assert first == second
    for batch in (opens[:split], opens[split:]):
        assert batch.count(str(homework)) == 1
        assert batch.count(str(textbook)) == 1


def test_scanned_textbook_is_a_text_layer_error(fixtures, tmp_path: Path) -> None:
    code = main(
        [
            str(fixtures["bare"]),
            str(fixtures["scanned"]),
            "-o",
            str(tmp_path / "out"),
        ]
    )
    assert code == 2
    assert not (tmp_path / "out" / "main.tex").exists()
