"""Classify faculty records into canonical teaching-area tags.

Keyword-to-category mapping lives in teaching_areas.csv (editable without
touching Python) so the map can grow as new schools use new department
naming conventions.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

TAXONOMY_CSV = Path(__file__).parent / "teaching_areas.csv"

# Known nav-chrome / boilerplate research_areas text that leaks through the
# scraper's own junk filters (parsers/html_utils.py) often enough, and by
# coincidence, to contain real category keywords (e.g. "MS Business
# Analytics" matches "business analytics"). Skipped defensively before
# classification. Matched as case-insensitive substrings.
JUNK_RESEARCH_AREAS_MARKERS = (
    "ms business analytics",
    "military at rice",
    "contact us",
    "recruiting events",
    "admissions overview",
    "for individuals for organizations",
    "view additional titles",
    "title title",
    "explore career journeys",
    "business partnerships menu",
    "branding guide",
    "view more",
)


def _looks_like_junk(text: str) -> bool:
    lower = text.lower()
    return any(marker in lower for marker in JUNK_RESEARCH_AREAS_MARKERS)


def _load_taxonomy() -> tuple[list[str], dict[str, list[re.Pattern]]]:
    categories: list[str] = []
    patterns: dict[str, list[re.Pattern]] = {}
    with TAXONOMY_CSV.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            category = (row.get("category") or "").strip()
            keyword = (row.get("keyword") or "").strip()
            if not category or not keyword:
                continue
            if category not in patterns:
                categories.append(category)
                patterns[category] = []
            patterns[category].append(
                re.compile(r"\b" + re.escape(keyword) + r"\b", re.IGNORECASE)
            )
    return categories, patterns


CATEGORIES, _PATTERNS = _load_taxonomy()


# A single genuine department/title/research-areas value rarely spans more
# than a handful of disciplines. Some schools' pages glue an entire site nav
# menu (which lists every department in the school) onto one faculty
# member's title/department field during scraping; that dump then matches
# nearly every category. If one field alone matches more than this many
# categories, treat it as contaminated nav/bio text and drop its
# contribution rather than trust it.
MAX_PLAUSIBLE_CATEGORIES_PER_FIELD = 4


def _matched_categories(text: str) -> set[str]:
    if not text:
        return set()
    return {
        category
        for category in CATEGORIES
        if any(pattern.search(text) for pattern in _PATTERNS[category])
    }


def classify_teaching_areas(
    department: str = "",
    title: str = "",
    research_areas: str = "",
) -> list[str]:
    """
    Return every canonical teaching-area category whose keywords appear in
    the given text. A record may legitimately match more than one category
    (e.g. Strategy + International Business).

    department and title are trusted signals, but research_areas is the
    broadest and noisiest (nav/bio chrome leaks through upstream
    extraction), so known junk substrings are dropped before matching.
    Each field is also matched independently and discarded if it alone
    implausibly spans many categories (see MAX_PLAUSIBLE_CATEGORIES_PER_FIELD).
    """
    research_areas = research_areas or ""
    if _looks_like_junk(research_areas):
        research_areas = ""

    matched: set[str] = set()
    for field_text in (department or "", title or "", research_areas):
        field_matches = _matched_categories(field_text)
        if len(field_matches) > MAX_PLAUSIBLE_CATEGORIES_PER_FIELD:
            continue
        matched.update(field_matches)

    return [category for category in CATEGORIES if category in matched]
