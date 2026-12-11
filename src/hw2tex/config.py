"""TOML configs for textbook numbering and printed-page offset."""

from __future__ import annotations

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10; tomllib arrived in 3.11
    import tomli as tomllib
from dataclasses import dataclass, replace
from pathlib import Path


@dataclass(frozen=True)
class BookConfig:
    """How a textbook numbers problems and how printed pages map onto the PDF.

    ``page_offset`` is subtracted from the 1-based PDF page to get the printed
    page. Larsen uses 11. Verstraete uses 0.
    """

    name: str = "default"
    numbering: str = "triple"
    page_offset: int = 0
    default_role: str = "problem"

    def with_offset(self, page_offset: int) -> BookConfig:
        return replace(self, page_offset=page_offset)


def load_config(path: str | Path) -> BookConfig:
    """Load a book config. Unknown keys are ignored."""
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    return BookConfig(
        name=str(data.get("name", "book")),
        numbering=str(data.get("numbering", "triple")),
        page_offset=int(data.get("page_offset", 0)),
        default_role=str(data.get("default_role", "problem")),
    )
