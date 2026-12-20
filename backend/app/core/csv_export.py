"""CSV text that is safe to open in a spreadsheet."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

_FORMULA_PREFIXES = ("=", "+", "-", "@")


def _safe_cell(value: Any) -> Any:
    """A leading apostrophe stops spreadsheets from running text as a formula."""
    return f"'{value}" if isinstance(value, str) and value.lstrip().startswith(_FORMULA_PREFIXES) else value


def to_csv(fieldnames: Sequence[str], rows: Iterable[Mapping[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows({key: _safe_cell(value) for key, value in row.items()} for row in rows)
    return buffer.getvalue()
