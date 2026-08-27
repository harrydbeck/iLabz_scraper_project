"""Export faculty records to Excel."""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from models import OUTPUT_COLUMNS, FacultyRecord


def export_to_excel(
    master_records: list[FacultyRecord],
    review_records: list[FacultyRecord],
    output_path: str | Path,
) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    master_sheet = workbook.active
    master_sheet.title = "Master List"
    _write_sheet(master_sheet, master_records)

    review_sheet = workbook.create_sheet("Needs Review")
    _write_sheet(review_sheet, review_records)

    workbook.save(path)
    return path


def _write_sheet(sheet, records: list[FacultyRecord]) -> None:
    sheet.append(OUTPUT_COLUMNS)

    # Track column widths while writing rather than re-scanning the sheet
    # once per column afterward (that was O(columns * rows) sheet reads;
    # this is a single O(rows) pass using data already in memory).
    max_lens = [len(col) for col in OUTPUT_COLUMNS]
    for record in records:
        row = [getattr(record, col, "") for col in OUTPUT_COLUMNS]
        sheet.append(row)
        for idx, value in enumerate(row):
            length = len(str(value or ""))
            if length > max_lens[idx]:
                max_lens[idx] = length

    for idx, max_len in enumerate(max_lens, start=1):
        sheet.column_dimensions[get_column_letter(idx)].width = min(max_len + 2, 60)
