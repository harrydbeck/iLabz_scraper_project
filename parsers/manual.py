"""Import manually gathered faculty rows from a CSV file."""

from __future__ import annotations

import csv
from pathlib import Path

from models import FacultyRecord, is_valid_email

COLUMN_ALIASES = {
    "title/rank": "title",
    "rank": "title",
    "school": "institution",
    "school_name": "institution",
    "university": "institution",
}


class ManualImporter:
    """Normalize manual CSV rows into FacultyRecord objects."""

    REQUIRED_COLUMNS = {"name", "institution"}

    def load(self, csv_path: str | Path, source_type: str = "manual") -> list[FacultyRecord]:
        path = Path(csv_path)
        if not path.exists():
            raise FileNotFoundError(f"Manual import file not found: {path}")

        records: list[FacultyRecord] = []
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                return records

            fieldnames = {self._normalize_column(name) for name in reader.fieldnames}
            missing = self.REQUIRED_COLUMNS - fieldnames
            if missing:
                raise ValueError(
                    f"{path} is missing required columns: {', '.join(sorted(missing))}"
                )

            for row in reader:
                normalized: dict[str, str] = {}
                for key, value in row.items():
                    if key is None:
                        # Row had more commas than the header — csv puts the
                        # overflow here as a list instead of a string. Don't
                        # crash the whole import over one malformed paste;
                        # keep the extra text as a note instead.
                        if value:
                            extra = "; ".join(
                                str(part).strip() for part in value if str(part).strip()
                            )
                            if extra:
                                normalized["notes"] = (
                                    f"{normalized.get('notes', '')}; {extra}".strip("; ")
                                )
                        continue
                    normalized[self._normalize_column(key)] = (value or "").strip()
                if not normalized.get("name"):
                    continue
                if self._is_placeholder_row(normalized):
                    continue

                record = FacultyRecord.from_row(
                    normalized,
                    defaults={
                        "source_url": str(path),
                        "source_type": source_type,
                        "confidence": "high",
                    },
                )
                if not is_valid_email(record.email):
                    flags = []
                    if record.email:
                        flags.append("invalid_email")
                    else:
                        flags.append("missing_email")
                    record.review_reason = "; ".join(flags)
                records.append(record)

        return records

    @staticmethod
    def _is_placeholder_row(row: dict[str, str]) -> bool:
        email = (row.get("email") or "").strip().lower()
        institution = (row.get("institution") or "").strip().lower()
        if email.endswith("@example.edu") or email.endswith("@example.com"):
            return True
        if "example" in institution or institution.startswith("sample "):
            return True
        return False

    @staticmethod
    def _normalize_column(column_name: str | None) -> str:
        key = (column_name or "").strip().lower()
        return COLUMN_ALIASES.get(key, key)
