"""Shared data models and constants."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

OUTPUT_COLUMNS = [
    "name",
    "title",
    "institution",
    "department",
    "email",
    "research_areas",
    "teaching_areas",
    "source_url",
    "source_type",
    "date_collected",
    "notes",
    "confidence",
    "review_reason",
    "linkedin_url",
    "linkedin_confidence",
    "linkedin_match_notes",
]

EMAIL_PATTERN = r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"
EMAIL_REGEX = re.compile(rf"^{EMAIL_PATTERN}$")
EMAIL_IN_TEXT_REGEX = re.compile(EMAIL_PATTERN)

USER_AGENT = (
    "IB-Professor-Outreach-Research/1.0 "
    "(academic survey outreach; contact: ib-outreach@localhost)"
)

DEFAULT_REQUEST_DELAY_SEC = 2.5
DUPLICATE_NAME_THRESHOLD = 85


@dataclass
class FacultyRecord:
    name: str = ""
    title: str = ""
    institution: str = ""
    department: str = ""
    email: str = ""
    research_areas: str = ""
    teaching_areas: str = ""
    source_url: str = ""
    source_type: str = ""
    date_collected: str = ""
    notes: str = ""
    confidence: str = "medium"
    review_reason: str = ""
    linkedin_url: str = ""
    linkedin_confidence: str = ""
    linkedin_match_notes: str = ""

    def to_row(self) -> dict[str, str]:
        return {col: getattr(self, col, "") for col in OUTPUT_COLUMNS}

    @classmethod
    def from_row(cls, row: dict[str, Any], defaults: dict[str, str] | None = None) -> FacultyRecord:
        defaults = defaults or {}
        data = {**defaults}
        for col in OUTPUT_COLUMNS:
            if col in row and row[col] is not None:
                data[col] = str(row[col]).strip()
        if not data.get("date_collected"):
            data["date_collected"] = date.today().isoformat()
        return cls(**{k: data.get(k, "") for k in OUTPUT_COLUMNS})


def is_valid_email(email: str) -> bool:
    return bool(email and EMAIL_REGEX.match(email.strip()))


def find_emails(text: str) -> list[str]:
    return EMAIL_IN_TEXT_REGEX.findall(text or "")


def normalize_name(name: str) -> str:
    cleaned = re.sub(r"\s+", " ", name.strip())
    cleaned = re.sub(r"[,.]", "", cleaned)
    return cleaned.lower()
