#!/usr/bin/env python3
"""Main runner for IB professor outreach list builder."""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from dedupe import dedupe_exact, flag_duplicate_pairs, split_review_rows
from export import export_to_excel
from models import DEFAULT_REQUEST_DELAY_SEC, FacultyRecord, is_valid_email
from parsers.browser import BrowserParser
from parsers.generic import GenericParser
from parsers.manual import ManualImporter
from parsers.html_utils import email_likely_belongs_to_name
from taxonomy import classify_teaching_areas


SOURCE_TYPES = {
    "faculty_directory",
    "editorial_board",
    "manual",
}

BROWSER_ALIASES = {"yes", "y", "true", "1", "browser", "on"}
OPTIONAL_ALIASES = {"yes", "y", "true", "1"}


def _clear_email_with_flags(record: FacultyRecord, extra_flags: tuple[str, ...]) -> FacultyRecord:
    """Blank a record's email and append review-reason flags (skipping duplicates)."""
    reasons = [p for p in record.review_reason.split("; ") if p]
    for flag in (*extra_flags, "missing_email"):
        if flag not in reasons:
            reasons.append(flag)
    return replace(record, email="", review_reason="; ".join(reasons))


def clear_overshared_emails(
    records: list[FacultyRecord],
    *,
    max_share: int = 2,
) -> list[FacultyRecord]:
    """
    Clear emails that appear on many distinct people at the same school.
    Catches shared assistant/staff mailboxes (e.g. Sloan profile chrome).
    """
    by_inst_email: dict[str, Counter[str]] = defaultdict(Counter)
    for record in records:
        email = (record.email or "").strip().lower()
        if not is_valid_email(email):
            continue
        by_inst_email[record.institution.strip().lower()][email] += 1

    blocked: set[tuple[str, str]] = set()
    for inst, counts in by_inst_email.items():
        for email, n in counts.items():
            if n > max_share:
                blocked.add((inst, email))
                logging.getLogger(__name__).info(
                    "Clearing overshared email %s at %s (seen %s times)",
                    email,
                    inst,
                    n,
                )

    if not blocked:
        return records

    cleaned: list[FacultyRecord] = []
    for record in records:
        email = (record.email or "").strip().lower()
        inst = record.institution.strip().lower()
        if (inst, email) in blocked:
            cleaned.append(_clear_email_with_flags(record, ("shared_staff_email",)))
        else:
            cleaned.append(record)
    return cleaned


def scrub_mismatched_emails(records: list[FacultyRecord]) -> list[FacultyRecord]:
    """Drop emails that do not plausibly belong to the person name."""
    cleaned: list[FacultyRecord] = []
    for record in records:
        email = (record.email or "").strip()
        if email and record.name and not email_likely_belongs_to_name(email, record.name):
            cleaned.append(_clear_email_with_flags(record, ("mismatched_email",)))
        else:
            cleaned.append(record)
    return cleaned


def apply_teaching_areas(records: list[FacultyRecord]) -> list[FacultyRecord]:
    """Tag each record with canonical teaching-area categories (see taxonomy.py)."""
    tagged: list[FacultyRecord] = []
    for record in records:
        areas = classify_teaching_areas(
            department=record.department,
            title=record.title,
            research_areas=record.research_areas,
        )
        tagged.append(replace(record, teaching_areas="; ".join(areas)))
    return tagged


def source_uses_browser(source: dict[str, str], force_browser: bool) -> bool:
    """Return True when this source should use Playwright instead of HTTP."""
    if source.get("source_type", "faculty_directory").lower() == "manual":
        return False
    if force_browser:
        return True
    return source.get("browser", "").strip().lower() in BROWSER_ALIASES


def source_is_optional(source: dict[str, str]) -> bool:
    return source.get("optional", "").strip().lower() in OPTIONAL_ALIASES


def required_source_needs_browser(sources: list[dict[str, str]], force_browser: bool) -> bool:
    """True if any non-optional source would use browser mode."""
    return any(
        source_uses_browser(source, force_browser) and not source_is_optional(source)
        for source in sources
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compile a deduplicated IB professor outreach list from configured sources."
    )
    parser.add_argument(
        "--sources",
        default="sources.csv",
        help=(
            "CSV with columns: url, source_type, school_name, department, notes, "
            "and optional browser (yes/no per row)"
        ),
    )
    parser.add_argument(
        "--output",
        default="output/master_list.xlsx",
        help="Path for the Excel output file",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULT_REQUEST_DELAY_SEC,
        help="Delay between HTTP requests in seconds (default: 2.5)",
    )
    parser.add_argument(
        "--log-file",
        default="output/scrape_log.txt",
        help="Path for scrape run log",
    )
    parser.add_argument(
        "--browser",
        action="store_true",
        help=(
            "Force Playwright browser mode for every faculty_directory and editorial_board "
            "source (overrides per-row browser=no in sources.csv)"
        ),
    )
    parser.add_argument(
        "--headed",
        action="store_true",
        help="Show the browser window while crawling (only for browser-mode sources)",
    )
    parser.add_argument(
        "--max-profiles",
        type=int,
        default=None,
        help="Limit profile pages visited per source (useful for testing with --browser)",
    )
    parser.add_argument(
        "--force-overwrite",
        action="store_true",
        help=(
            "Overwrite master_list.xlsx even if some faculty_directory sources failed "
            "or returned zero rows (default: write incomplete_* and keep prior master)"
        ),
    )
    return parser.parse_args()


def configure_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    # Avoid duplicate handlers when re-run in-process
    if root.handlers:
        for handler in list(root.handlers):
            root.removeHandler(handler)
            handler.close()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
        force=True,
    )


def load_sources(sources_path: Path) -> list[dict[str, str]]:
    if not sources_path.exists():
        raise FileNotFoundError(f"Sources file not found: {sources_path}")

    rows: list[dict[str, str]] = []
    with sources_path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            normalized: dict[str, str] = {}
            for key, value in row.items():
                if key is None:
                    if value:
                        extra = "; ".join(str(part).strip() for part in value if str(part).strip())
                        if extra:
                            normalized["notes"] = f"{normalized.get('notes', '')}; {extra}".strip("; ")
                    continue
                field = key.strip().lower()
                normalized[field] = (value or "").strip()
            if not normalized.get("url"):
                continue
            rows.append(normalized)
    return rows


def decide_master_overwrite(*, incomplete: bool, force_overwrite: bool) -> bool:
    """Return True when master_list.xlsx should be replaced."""
    return (not incomplete) or force_overwrite


def run() -> int:
    args = parse_args()
    log_path = Path(args.log_file)
    configure_logging(log_path)
    logger = logging.getLogger(__name__)

    mode = "mixed" if not args.browser else "browser-all"
    logger.info("Starting IB outreach list build (mode=%s)", mode)
    sources_path = Path(args.sources)
    sources = load_sources(sources_path)
    logger.info("Loaded %s source rows from %s", len(sources), sources_path)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    generic_parser = GenericParser(delay_sec=args.delay)
    need_browser = args.browser or any(source_uses_browser(source, False) for source in sources)
    browser_parser: BrowserParser | None = (
        BrowserParser(
            delay_sec=args.delay,
            headed=args.headed,
            max_profiles=args.max_profiles,
        )
        if need_browser
        else None
    )

    manual_importer = ManualImporter()
    all_records: list[FacultyRecord] = []
    source_outcomes: list[tuple[str, str, str, int]] = []  # url, type, status, count
    incomplete = False

    try:
        if browser_parser is not None:
            try:
                browser_parser.start()
            except Exception:
                logger.exception(
                    "Failed to launch Playwright browser. "
                    "Run from Terminal.app (not Cursor sandbox) after ./setup_browser.sh"
                )
                browser_parser = None
                # Only block completeness if a required (non-optional) source
                # actually needs the browser — an all-optional browser source
                # set shouldn't fail the whole run.
                if required_source_needs_browser(sources, args.browser):
                    incomplete = True

        for source in sources:
            url = source["url"]
            source_type = source.get("source_type", "faculty_directory").lower()
            institution = source.get("school_name", "")
            department = source.get("department", "")
            notes = source.get("notes", "")
            use_browser = source_uses_browser(source, args.browser)
            optional = source_is_optional(source)

            if source_type not in SOURCE_TYPES:
                logger.error("Unknown source_type '%s' for %s", source_type, url)
                source_outcomes.append((url, source_type, "error", 0))
                if not optional:
                    incomplete = True
                continue

            try:
                if source_type == "manual":
                    records = manual_importer.load(url, source_type=source_type)
                elif use_browser and source_type in {"faculty_directory", "editorial_board"}:
                    if browser_parser is None:
                        logger.error("Skipping %s — browser unavailable for this run", url)
                        source_outcomes.append((url, source_type, "error", 0))
                        if not optional:
                            incomplete = True
                        continue
                    logger.info("Using browser mode for %s", url)
                    records = browser_parser.parse_source(
                        url=url,
                        source_type=source_type,
                        institution=institution,
                        department=department,
                        notes=notes,
                    )
                else:
                    logger.info("Using HTTP mode for %s", url)
                    records = generic_parser.parse_source(
                        url=url,
                        source_type=source_type,
                        institution=institution,
                        department=department,
                        notes=notes,
                    )
            except Exception as exc:
                if optional:
                    logger.warning(
                        "Optional source failed (ignored for completeness): %s (%s: %s)",
                        url,
                        type(exc).__name__,
                        exc,
                    )
                    source_outcomes.append((url, source_type, "error", 0))
                else:
                    logger.exception(
                        "Failed to process source %s (%s): %s", url, source_type, exc
                    )
                    source_outcomes.append((url, source_type, "error", 0))
                    if source_type != "manual":
                        incomplete = True
                continue

            count = len(records)
            if not records:
                logger.warning("ZERO RESULTS: %s (%s)", url, source_type)
                status = "zero"
                if source_type != "manual" and not optional:
                    incomplete = True
                elif optional:
                    logger.warning("Optional source returned zero (ignored for completeness): %s", url)
            else:
                logger.info("Collected %s records from %s", count, url)
                status = "ok"
            source_outcomes.append((url, source_type, status, count))
            all_records.extend(records)
    finally:
        if browser_parser is not None:
            browser_parser.close()

    all_records = scrub_mismatched_emails(all_records)
    all_records = clear_overshared_emails(all_records)
    all_records = apply_teaching_areas(all_records)

    deduped, removed_exact = dedupe_exact(all_records)
    if removed_exact:
        logger.info("Removed %s exact duplicate rows", len(removed_exact))

    deduped = flag_duplicate_pairs(deduped)
    master, review = split_review_rows(deduped)
    review.extend(removed_exact)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    stamped_path = output_path.with_name(f"{output_path.stem}_{stamp}{output_path.suffix}")

    # Always keep a timestamped copy of this run
    stamped_written = export_to_excel(master, review, str(stamped_path))
    logger.info(
        "Wrote timestamped copy: %s (%s master / %s review)",
        stamped_written,
        len(master),
        len(review),
    )

    allow_overwrite = decide_master_overwrite(
        incomplete=incomplete,
        force_overwrite=args.force_overwrite,
    )
    if allow_overwrite:
        written = export_to_excel(master, review, str(output_path))
        logger.info("Updated %s (%s master / %s review)", written, len(master), len(review))
    else:
        incomplete_path = output_path.with_name(
            f"{output_path.stem}_incomplete_{stamp}{output_path.suffix}"
        )
        written = export_to_excel(master, review, str(incomplete_path))
        logger.error(
            "Incomplete scrape (some faculty_directory sources failed or returned zero). "
            "Wrote %s and left prior %s untouched. Re-run with --force-overwrite to replace it.",
            written,
            output_path,
        )
        for url, stype, status, count in source_outcomes:
            if stype == "manual":
                continue
            if status != "ok":
                src_optional = False
                for s in sources:
                    if s.get("url") == url:
                        src_optional = source_is_optional(s)
                        break
                # Optional zeros and optional errors do not block overwrite
                if src_optional:
                    continue
                logger.error("  incomplete source: %s status=%s count=%s", url, status, count)

    logger.info("Finished at %s", datetime.now().isoformat(timespec="seconds"))
    if incomplete and not args.force_overwrite:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
