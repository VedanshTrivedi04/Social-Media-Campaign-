from __future__ import annotations

import io
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.exports.data import COLUMNS, ExportData, clean_text, row_values

WIDTHS = (6, 12, 8, 12, 11, 18, 14, 32, 40, 60, 26, 32, 11, 7)
HEADER_FILL = PatternFill("solid", fgColor="0F766E")
HEADER_FONT = Font(bold=True, color="FFFFFF")
WRAP = Alignment(wrap_text=True, vertical="top")


def _write(sheet: Worksheet, row: int, column: int, value: Any) -> None:
    cell = sheet.cell(row=row, column=column)
    if isinstance(value, str):
        cell.value = clean_text(value)
        cell.data_type = "s"  # never let text starting with "=" become a formula
    else:
        cell.value = value
    cell.alignment = WRAP


def _header(sheet: Worksheet, titles: tuple[str, ...]) -> None:
    for column, title in enumerate(titles, 1):
        _write(sheet, 1, column, title)
        cell = sheet.cell(row=1, column=column)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT


def _strategy_rows(data: ExportData) -> list[tuple[str, str]]:
    s = data.strategy
    if s is None:
        return [("Strategy", "Not generated yet")]
    rows = [
        ("Campaign", s.campaign_name),
        ("Big idea", s.big_idea),
        ("Tagline", s.tagline),
        ("Positioning", s.positioning),
        ("Posting frequency", s.posting_frequency),
    ]
    rows += [(f"Message: {m.persona}", m.key_message) for m in s.personas_messages]
    rows += [(f"Pillar: {p.name} ({p.share_pct}%)", p.description) for p in s.pillars]
    rows += [
        (f"Phase: {f.stage.value} (days {f.days})", f"{f.goal}. {'; '.join(f.tactics)}")
        for f in s.funnel_phases
    ]
    rows += [
        (f"Platform: {m.platform} ({m.posts_count} posts, {m.budget_pct}% budget)", m.role)
        for m in s.platform_mix
    ]
    rows += [(f"KPI: {k.metric}", f"{k.target} {k.unit}") for k in s.kpis]
    tags = s.hashtag_strategy
    rows.append(("Hashtags", " ".join(tags.branded + tags.niche + tags.broad)))
    rows.append(("Risks", "\n".join(s.risks)))
    rows.append(("Assumptions", "\n".join(s.assumptions)))
    return rows


def render_xlsx(data: ExportData) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Calendar"
    _header(sheet, COLUMNS)
    for row, post in enumerate(data.posts, 2):
        for column, value in enumerate(row_values(post), 1):
            _write(sheet, row, column, value)
    for column, width in enumerate(WIDTHS, 1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions

    strategy = workbook.create_sheet("Strategy")
    _header(strategy, ("Item", "Detail"))
    for row, (item, detail) in enumerate(_strategy_rows(data), 2):
        _write(strategy, row, 1, item)
        _write(strategy, row, 2, detail)
    strategy.column_dimensions["A"].width = 44
    strategy.column_dimensions["B"].width = 100
    strategy.freeze_panes = "A2"

    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()
