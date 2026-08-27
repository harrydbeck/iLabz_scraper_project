"""Unit tests for LinkedIn candidate search/filtering/scoring (no real network calls)."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from linkedin_search import (
    extract_candidate_name,
    find_linkedin_match,
    is_linkedin_profile_url,
    score_candidate,
)
from models import FacultyRecord


class ExtractCandidateNameTests(unittest.TestCase):
    def test_name_title_company_format(self) -> None:
        self.assertEqual(
            extract_candidate_name("Jane Doe - Professor of Finance - NYU Stern | LinkedIn"),
            "Jane Doe",
        )

    def test_name_only_format(self) -> None:
        self.assertEqual(extract_candidate_name("Jane Doe | LinkedIn"), "Jane Doe")

    def test_no_separators(self) -> None:
        self.assertEqual(extract_candidate_name("Jane Doe"), "Jane Doe")


class LinkedInProfileUrlTests(unittest.TestCase):
    def test_accepts_profile_url(self) -> None:
        self.assertTrue(is_linkedin_profile_url("https://www.linkedin.com/in/jane-doe/"))
        self.assertTrue(is_linkedin_profile_url("https://linkedin.com/in/jane-doe-123"))

    def test_rejects_company_page(self) -> None:
        self.assertFalse(is_linkedin_profile_url("https://www.linkedin.com/company/nyu-stern/"))

    def test_rejects_article(self) -> None:
        self.assertFalse(
            is_linkedin_profile_url("https://www.linkedin.com/pulse/some-article-title")
        )

    def test_rejects_unrelated_site(self) -> None:
        self.assertFalse(is_linkedin_profile_url("https://www.nyu.edu/faculty/jane-doe"))


class ScoreCandidateTests(unittest.TestCase):
    def test_strong_match_scores_high(self) -> None:
        record = FacultyRecord(
            name="Jane Doe",
            title="Professor of Finance",
            institution="New York University",
            department="Finance",
        )
        candidate = {
            "title": "Jane Doe - Professor of Finance - New York University | LinkedIn",
            "link": "https://www.linkedin.com/in/jane-doe/",
            "snippet": "Finance faculty at NYU Stern School of Business.",
        }
        score, reason = score_candidate(record, candidate)
        self.assertGreaterEqual(score, 90)
        self.assertIn("name=100", reason)
        self.assertIn("institution=matched", reason)
        self.assertIn("title=matched", reason)

    def test_wrong_person_scores_low(self) -> None:
        record = FacultyRecord(
            name="Jane Doe",
            title="Professor of Finance",
            institution="New York University",
            department="Finance",
        )
        candidate = {
            "title": "John Smith - Marketing Manager - Acme Corp | LinkedIn",
            "link": "https://www.linkedin.com/in/john-smith/",
            "snippet": "Marketing professional with 10 years of experience.",
        }
        score, reason = score_candidate(record, candidate)
        self.assertLess(score, 40)

    def test_right_name_wrong_institution_scores_medium(self) -> None:
        record = FacultyRecord(
            name="Jane Doe",
            title="Professor of Finance",
            institution="New York University",
            department="Finance",
        )
        candidate = {
            "title": "Jane Doe - Marketing Director - Acme Corp | LinkedIn",
            "link": "https://www.linkedin.com/in/jane-doe-marketing/",
            "snippet": "Leading marketing initiatives at Acme Corp.",
        }
        score, _ = score_candidate(record, candidate)
        self.assertGreaterEqual(score, 60)  # name match alone
        self.assertLess(score, 90)  # but no institution/title corroboration


class FindLinkedInMatchTests(unittest.TestCase):
    def _record(self) -> FacultyRecord:
        return FacultyRecord(
            name="Jane Doe",
            title="Professor of Finance",
            institution="New York University",
            department="Finance",
        )

    @patch("linkedin_search.search_linkedin_candidates")
    def test_picks_best_scoring_candidate(self, mock_search) -> None:
        mock_search.return_value = [
            {
                "title": "John Smith - Marketing Manager - Acme Corp | LinkedIn",
                "link": "https://www.linkedin.com/in/john-smith/",
                "snippet": "Marketing professional.",
            },
            {
                "title": "Jane Doe - Professor of Finance - New York University | LinkedIn",
                "link": "https://www.linkedin.com/in/jane-doe/",
                "snippet": "Finance faculty at NYU Stern.",
            },
        ]
        url, confidence, notes = find_linkedin_match(self._record(), "key", "cx")
        self.assertEqual(url, "https://www.linkedin.com/in/jane-doe/")
        self.assertGreaterEqual(confidence, 90)
        self.assertIn("name=100", notes)

    @patch("linkedin_search.search_linkedin_candidates")
    def test_below_threshold_returns_blank(self, mock_search) -> None:
        mock_search.return_value = [
            {
                "title": "John Smith - Marketing Manager - Acme Corp | LinkedIn",
                "link": "https://www.linkedin.com/in/john-smith/",
                "snippet": "Marketing professional.",
            }
        ]
        url, confidence, notes = find_linkedin_match(self._record(), "key", "cx")
        self.assertEqual(url, "")
        self.assertEqual(confidence, 0)
        self.assertIn("below threshold", notes)

    @patch("linkedin_search.search_linkedin_candidates")
    def test_no_profile_candidates_returns_blank(self, mock_search) -> None:
        mock_search.return_value = [
            {
                "title": "New York University Finance Department | LinkedIn",
                "link": "https://www.linkedin.com/company/nyu-stern/",
                "snippet": "Company page.",
            }
        ]
        url, confidence, notes = find_linkedin_match(self._record(), "key", "cx")
        self.assertEqual(url, "")
        self.assertEqual(confidence, 0)
        self.assertIn("no linkedin.com/in candidates found", notes)

    @patch("linkedin_search.search_linkedin_candidates")
    def test_flags_ambiguous_close_scores(self, mock_search) -> None:
        mock_search.return_value = [
            {
                "title": "Jane Doe - Professor of Finance - New York University | LinkedIn",
                "link": "https://www.linkedin.com/in/jane-doe/",
                "snippet": "Finance faculty at NYU Stern.",
            },
            {
                "title": "Jane Doe - Finance Lecturer - New York University | LinkedIn",
                "link": "https://www.linkedin.com/in/jane-doe-2/",
                "snippet": "Finance lecturer at NYU.",
            },
        ]
        _, _, notes = find_linkedin_match(self._record(), "key", "cx")
        self.assertIn("ambiguous", notes)


if __name__ == "__main__":
    unittest.main()
