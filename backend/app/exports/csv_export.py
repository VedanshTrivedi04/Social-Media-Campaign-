from __future__ import annotations

import csv
import io

from app.exports.data import COLUMNS, ExportData, clean_text, looks_like_formula, row_values


def _safe(value: str | int | float) -> str | int | float:
    if isinstance(value, str):
        value = clean_text(value)
        # Prefixing a quote stops spreadsheet apps running the cell as a formula.
        if looks_like_formula(value):
            return "'" + value
    return value


def render_csv(data: ExportData) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(COLUMNS)
    writer.writerows([_safe(v) for v in row_values(post)] for post in data.posts)
    # The BOM makes Excel read Devanagari and the rupee sign correctly.
    return buffer.getvalue().encode("utf-8-sig")
