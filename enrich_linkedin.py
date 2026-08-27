#!/usr/bin/env python3
"""Find and score LinkedIn profile matches for records in an existing workbook."""

from __future__ import annotations

import argparse
import os
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from export import export_to_excel
from filter_list import load_records
from linkedin_search import find_linkedin_match
from models import DEFAULT_REQUEST_DELAY_SEC, FacultyRecord


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Find and score candidate LinkedIn profile URLs for every record in "
            "an existing scraped/filtered workbook (e.g. a filter_list.py output)."
        )
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Workbook to enrich, e.g. output/filtered_international-business_....xlsx",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Path for the enriched workbook (default: output/linkedin_enriched_<timestamp>.xlsx)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULT_REQUEST_DELAY_SEC,
        help="Seconds to sleep between API calls (default: 2.5)",
    )
    parser.add_argument(
        "--min-confidence",
        type=int,
        default=55,
        help="Minimum score (0-100) required to accept a match (default: 55)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only process the first N records per sheet (cheap dry run)",
    )
    return parser.parse_args()


def enrich_records(
    records: list[FacultyRecord],
    api_key: str,
    cx: str,
    *,
    min_confidence: int,
    delay: float,
    limit: int | None,
) -> list[FacultyRecord]:
    to_process = records if limit is None else records[:limit]
    remainder = [] if limit is None else records[limit:]

    enriched: list[FacultyRecord] = []
    for i, record in enumerate(to_process, start=1):
        url, confidence, notes = find_linkedin_match(
            record, api_key, cx, min_confidence=min_confidence
        )
        enriched.append(
            replace(
                record,
                linkedin_url=url,
                linkedin_confidence=str(confidence) if url else "",
                linkedin_match_notes=notes,
            )
        )
        status = f"matched ({confidence})" if url else "no match"
        print(f"[{i}/{len(to_process)}] {record.name}: {status} — {notes}")
        if i < len(to_process):
            time.sleep(delay)

    return enriched + remainder


def run() -> int:
    args = parse_args()

    api_key = os.environ.get("GOOGLE_CSE_API_KEY", "").strip()
    cx = os.environ.get("GOOGLE_CSE_CX", "").strip()
    if not api_key or not cx:
        raise SystemExit(
            "Missing Google Custom Search credentials.\n"
            "Set GOOGLE_CSE_API_KEY and GOOGLE_CSE_CX environment variables "
            "(see README.md for how to get them) before running this script."
        )

    input_path = Path(args.input)
    by_sheet = load_records(input_path)

    enriched_master = enrich_records(
        by_sheet.get("Master List", []),
        api_key,
        cx,
        min_confidence=args.min_confidence,
        delay=args.delay,
        limit=args.limit,
    )
    enriched_review = enrich_records(
        by_sheet.get("Needs Review", []),
        api_key,
        cx,
        min_confidence=args.min_confidence,
        delay=args.delay,
        limit=args.limit,
    )

    if args.output:
        output_path = Path(args.output)
    else:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = Path("output") / f"linkedin_enriched_{stamp}.xlsx"

    written = export_to_excel(enriched_master, enriched_review, str(output_path))
    all_rows = enriched_master + enriched_review
    matched = sum(1 for r in all_rows if r.linkedin_url)
    print(f"Wrote {written} ({matched}/{len(all_rows)} matched at >= {args.min_confidence} confidence)")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
