"""Deduplicate and flag likely duplicate faculty records."""

from __future__ import annotations

from dataclasses import replace

from rapidfuzz import fuzz

from models import DUPLICATE_NAME_THRESHOLD, FacultyRecord, is_valid_email, normalize_name


def flag_duplicate_pairs(records: list[FacultyRecord]) -> list[FacultyRecord]:
    """Flag records with likely duplicate names at the same institution."""
    indexed = list(enumerate(records))
    flagged_pairs: set[int] = set()

    by_institution: dict[str, list[tuple[int, FacultyRecord]]] = {}
    for idx, record in indexed:
        key = record.institution.strip().lower()
        by_institution.setdefault(key, []).append((idx, record))

    for entries in by_institution.values():
        # Precompute once per entry — the nested loop below previously
        # recomputed normalize_name(record_b.name) once per (i, j) pair
        # instead of once per record (O(n^2) instead of O(n) calls).
        normalized = [normalize_name(record.name) for _, record in entries]

        for i in range(len(entries)):
            idx_a, record_a = entries[i]
            norm_a = normalized[i]
            if not norm_a:
                continue
            for j in range(i + 1, len(entries)):
                idx_b, record_b = entries[j]
                norm_b = normalized[j]
                if not norm_b:
                    continue

                score = fuzz.token_sort_ratio(norm_a, norm_b)
                if score >= DUPLICATE_NAME_THRESHOLD and norm_a != norm_b:
                    flagged_pairs.update({idx_a, idx_b})
                    pair_note = f"possible_duplicate_of={record_b.name} (score={score})"
                    records[idx_a] = _append_review_reason(records[idx_a], "possible_duplicate", pair_note)
                    pair_note_b = f"possible_duplicate_of={record_a.name} (score={score})"
                    records[idx_b] = _append_review_reason(records[idx_b], "possible_duplicate", pair_note_b)

    return records


def _record_richness(record: FacultyRecord) -> tuple[int, int, int, int]:
    """Sort key: valid email, research, department, then confidence."""
    confidence_rank = {"high": 3, "medium": 2, "low": 1}
    return (
        1 if is_valid_email(record.email) else 0,
        1 if (record.research_areas or "").strip() else 0,
        1 if (record.department or "").strip() else 0,
        confidence_rank.get(record.confidence, 0),
    )


def _keep_richer(
    best_by_key: dict[tuple, FacultyRecord],
    key: tuple,
    record: FacultyRecord,
    removed: list[FacultyRecord],
) -> None:
    existing = best_by_key.get(key)
    if existing is None:
        best_by_key[key] = record
        return
    if _record_richness(record) > _record_richness(existing):
        removed.append(_append_review_reason(existing, "exact_duplicate_removed"))
        best_by_key[key] = record
    else:
        removed.append(_append_review_reason(record, "exact_duplicate_removed"))


def dedupe_exact(records: list[FacultyRecord]) -> tuple[list[FacultyRecord], list[FacultyRecord]]:
    """
    Remove exact duplicates.

    Identity rules:
    - Valid email → unique by (email, institution). Distinct emails never collapse,
      even when placeholder names match (McCombs section-heading bug).
    - Missing email → unique by (normalized name, institution), and also merges into
      an existing email-backed row with the same name+institution.
    """
    best_by_key: dict[tuple, FacultyRecord] = {}
    name_to_email_key: dict[tuple[str, str], tuple] = {}
    removed: list[FacultyRecord] = []
    unnamed: list[FacultyRecord] = []

    for record in records:
        institution = record.institution.strip().lower()
        normalized_name = normalize_name(record.name)
        email = (record.email or "").strip().lower()
        has_email = is_valid_email(email)

        if not normalized_name and not has_email:
            unnamed.append(_append_review_reason(record, "missing_name"))
            continue

        if has_email:
            key: tuple = ("email", email, institution)
            # Absorb a previously stored name-only twin
            if normalized_name:
                name_key = ("name", normalized_name, institution)
                if name_key in best_by_key:
                    other = best_by_key.pop(name_key)
                    other_with_email = (
                        other
                        if is_valid_email(other.email)
                        else replace(other, email=record.email)
                    )
                    if _record_richness(record) >= _record_richness(other_with_email):
                        removed.append(_append_review_reason(other, "exact_duplicate_removed"))
                    else:
                        removed.append(_append_review_reason(record, "exact_duplicate_removed"))
                        record = other_with_email
                name_to_email_key[(normalized_name, institution)] = key
            _keep_richer(best_by_key, key, record, removed)
            continue

        # No email: merge into email-backed same name when available
        if not normalized_name:
            unnamed.append(_append_review_reason(record, "missing_name"))
            continue
        email_key = name_to_email_key.get((normalized_name, institution))
        if email_key is not None:
            _keep_richer(best_by_key, email_key, record, removed)
        else:
            _keep_richer(best_by_key, ("name", normalized_name, institution), record, removed)

    return list(best_by_key.values()) + unnamed, removed


def split_review_rows(records: list[FacultyRecord]) -> tuple[list[FacultyRecord], list[FacultyRecord]]:
    """Split records into master list and needs-review list."""
    master: list[FacultyRecord] = []
    review: list[FacultyRecord] = []

    for record in records:
        needs_review = bool(record.review_reason) or record.confidence == "low"
        if needs_review:
            review.append(record)
        else:
            master.append(record)

    return master, review


def _append_review_reason(record: FacultyRecord, reason: str, note: str = "") -> FacultyRecord:
    reasons = [part for part in record.review_reason.split("; ") if part]
    if reason not in reasons:
        reasons.append(reason)

    notes = record.notes
    if note:
        notes = f"{notes}; {note}".strip("; ")

    return replace(record, review_reason="; ".join(reasons), notes=notes)
