#!/usr/bin/env python3
"""Filter an existing master list by teaching area (department/research area)."""

from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import openpyxl

from export import export_to_excel
from models import FacultyRecord
from taxonomy import CATEGORIES, classify_teaching_areas

SHEET_NAMES = ("Master List", "Needs Review")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Filter a scraped master list down to one or more teaching areas."
    )
    parser.add_argument(
        "--area",
        action="append",
        default=[],
        help=(
            "Canonical teaching-area category to keep (repeatable; OR logic). "
            "See --list-areas for valid values."
        ),
    )
    parser.add_argument(
        "--list-areas",
        action="store_true",
        help="Print every canonical teaching-area category and exit.",
    )
    parser.add_argument(
        "--input",
        default="output/master_list.xlsx",
        help="Path to the master list workbook to filter (default: output/master_list.xlsx)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Path for the filtered workbook (default: output/filtered_<areas>_<timestamp>.xlsx)",
    )
    return parser.parse_args()


def resolve_areas(requested: list[str]) -> list[str]:
    """Map user-typed area names (case-insensitive) onto canonical category names."""
    by_lower = {category.lower(): category for category in CATEGORIES}
    resolved: list[str] = []
    unknown: list[str] = []
    for area in requested:
        canonical = by_lower.get(area.strip().lower())
        if canonical:
            resolved.append(canonical)
        else:
            unknown.append(area)
    if unknown:
        raise SystemExit(
            f"Unknown --area value(s): {', '.join(unknown)}\n"
            f"Valid areas: {', '.join(CATEGORIES)}"
        )
    return resolved


def load_records(path: Path) -> dict[str, list[FacultyRecord]]:
    if not path.exists():
        raise FileNotFoundError(f"Input workbook not found: {path}")
    workbook = openpyxl.load_workbook(path, read_only=True)
    by_sheet: dict[str, list[FacultyRecord]] = {}
    for sheet_name in SHEET_NAMES:
        if sheet_name not in workbook.sheetnames:
            by_sheet[sheet_name] = []
            continue
        sheet = workbook[sheet_name]
        rows = list(sheet.iter_rows(values_only=True))
        if not rows:
            by_sheet[sheet_name] = []
            continue
        header = [str(col or "").strip() for col in rows[0]]
        records = []
        for raw_row in rows[1:]:
            row = dict(zip(header, raw_row))
            records.append(FacultyRecord.from_row(row))
        by_sheet[sheet_name] = records
    return by_sheet


def filter_records(
    records: list[FacultyRecord], wanted_areas: set[str]
) -> list[FacultyRecord]:
    kept: list[FacultyRecord] = []
    for record in records:
        areas = classify_teaching_areas(
            department=record.department,
            title=record.title,
            research_areas=record.research_areas,
        )
        if wanted_areas.intersection(areas):
            kept.append(replace(record, teaching_areas="; ".join(areas)))
    return kept


def run() -> int:
    args = parse_args()

    if args.list_areas:
        for category in CATEGORIES:
            print(category)
        return 0

    if not args.area:
        raise SystemExit("Provide at least one --area (or use --list-areas to see options).")

    wanted = set(resolve_areas(args.area))

    input_path = Path(args.input)
    by_sheet = load_records(input_path)

    filtered_master = filter_records(by_sheet.get("Master List", []), wanted)
    filtered_review = filter_records(by_sheet.get("Needs Review", []), wanted)

    if args.output:
        output_path = Path(args.output)
    else:
        slug = "-".join(area.lower().replace(" ", "-").replace("&", "and") for area in sorted(wanted))
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = Path("output") / f"filtered_{slug}_{stamp}.xlsx"

    written = export_to_excel(filtered_master, filtered_review, str(output_path))
    print(
        f"Wrote {written} "
        f"({len(filtered_master)} master / {len(filtered_review)} review) "
        f"for areas: {', '.join(sorted(wanted))}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
