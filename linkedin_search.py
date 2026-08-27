"""Find and score candidate LinkedIn profiles for faculty records.

Never connects to linkedin.com directly (LinkedIn's User Agreement prohibits
automated scraping and actively blocks it). Instead this searches via the
Google Custom Search JSON API and scores candidates using only the search
result's title/snippet text.
"""

from __future__ import annotations

import re

import requests
from rapidfuzz import fuzz

from models import FacultyRecord, normalize_name

GOOGLE_CSE_ENDPOINT = "https://www.googleapis.com/customsearch/v1"

LINKEDIN_PROFILE_PATTERN = re.compile(
    r"^https?://([a-z]{2,3}\.)?linkedin\.com/in/[^/?#]+/?", re.IGNORECASE
)

# Ambiguity flag: how close (in points) a runner-up can score to the winner
# before we note it as worth a human double-check.
AMBIGUITY_MARGIN = 10

# Too generic to count as a real title/department match on their own.
TITLE_KEYWORD_STOPWORDS = {
    "professor",
    "department",
    "university",
    "school",
    "business",
    "clinical",
    "assistant",
    "associate",
    "director",
    "chair",
    "faculty",
    "lecturer",
}


def is_linkedin_profile_url(url: str) -> bool:
    """True only for individual LinkedIn profile URLs (linkedin.com/in/...)."""
    return bool(LINKEDIN_PROFILE_PATTERN.match(url or ""))


def extract_candidate_name(title: str) -> str:
    """
    LinkedIn search result titles are typically formatted
    "Name - Title - Company | LinkedIn" or "Name | LinkedIn". Return just
    the name segment.
    """
    text = (title or "").split("|")[0]
    text = text.split(" - ")[0]
    return text.strip()


def _keywords(text: str) -> set[str]:
    words = re.findall(r"[A-Za-z]{4,}", text or "")
    return {w.lower() for w in words if w.lower() not in TITLE_KEYWORD_STOPWORDS}


def _has_title_keyword_overlap(record: FacultyRecord, combined_text: str) -> bool:
    keywords = _keywords(record.title) | _keywords(record.department)
    if not keywords:
        return False
    lower = combined_text.lower()
    return any(keyword in lower for keyword in keywords)


def score_candidate(record: FacultyRecord, candidate: dict) -> tuple[int, str]:
    """
    Score how well a search-result candidate matches a faculty record.
    Returns (0-100 composite score, human-readable breakdown string).
    """
    title = candidate.get("title", "") or ""
    snippet = candidate.get("snippet", "") or ""
    combined = f"{title} {snippet}"

    candidate_name = extract_candidate_name(title)
    name_score = 0
    if record.name and candidate_name:
        name_score = fuzz.token_sort_ratio(
            normalize_name(record.name), normalize_name(candidate_name)
        )
    name_points = round(0.70 * name_score)

    institution = (record.institution or "").strip()
    institution_hit = bool(institution) and fuzz.partial_ratio(
        institution.lower(), combined.lower()
    ) >= 85
    institution_points = 20 if institution_hit else 0

    title_hit = _has_title_keyword_overlap(record, combined)
    title_points = 10 if title_hit else 0

    total = min(100, name_points + institution_points + title_points)
    reason = (
        f"name={name_score}"
        f"; institution={'matched' if institution_hit else 'not found'}"
        f"; title={'matched' if title_hit else 'not found'}"
    )
    return total, reason


def search_linkedin_candidates(
    query: str, api_key: str, cx: str, num: int = 5
) -> list[dict]:
    """Call the Google Custom Search JSON API and return {title, link, snippet} rows."""
    response = requests.get(
        GOOGLE_CSE_ENDPOINT,
        params={"key": api_key, "cx": cx, "q": query, "num": num},
        timeout=15,
    )
    response.raise_for_status()
    items = response.json().get("items", []) or []
    return [
        {
            "title": item.get("title", ""),
            "link": item.get("link", ""),
            "snippet": item.get("snippet", ""),
        }
        for item in items
    ]


def find_linkedin_match(
    record: FacultyRecord,
    api_key: str,
    cx: str,
    min_confidence: int = 55,
    num: int = 5,
) -> tuple[str, int, str]:
    """
    Find the best-matching LinkedIn profile URL for a faculty record.
    Returns (url, confidence 0-100, notes). If nothing clears
    min_confidence, url is "" and notes explains the best near-miss.
    """
    query = f'"{record.name}" "{record.institution}" site:linkedin.com/in'.strip()
    try:
        results = search_linkedin_candidates(query, api_key, cx, num=num)
    except Exception as exc:
        return "", 0, f"search failed: {exc}"

    candidates = [r for r in results if is_linkedin_profile_url(r.get("link", ""))]
    if not candidates:
        return "", 0, "no linkedin.com/in candidates found"

    scored = sorted(
        (((score_candidate(record, c)), c) for c in candidates),
        key=lambda pair: pair[0][0],
        reverse=True,
    )
    (best_score, best_reason), best_candidate = scored[0]

    ambiguous_note = ""
    if len(scored) > 1:
        (runner_score, _), _ = scored[1]
        if best_score - runner_score <= AMBIGUITY_MARGIN:
            ambiguous_note = f"; ambiguous: runner-up scored {runner_score}"

    if best_score < min_confidence:
        return (
            "",
            0,
            f"best candidate scored {best_score}/100 ({best_reason}), "
            f"below threshold {min_confidence}",
        )

    return best_candidate["link"], best_score, f"{best_reason}{ambiguous_note}"
