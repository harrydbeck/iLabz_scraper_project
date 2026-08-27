"""Unit tests for teaching-area classification."""

from __future__ import annotations

import unittest

from taxonomy import classify_teaching_areas


class KnownVariantTests(unittest.TestCase):
    def test_department_only(self) -> None:
        self.assertEqual(
            classify_teaching_areas(department="Accounting"), ["Accounting"]
        )

    def test_title_signals_area_when_department_is_generic(self) -> None:
        # "Management" alone is deliberately not a keyword (too generic — collides
        # with "risk management", "brand management", etc.), so only the title's
        # specific subfield should match here.
        self.assertEqual(
            classify_teaching_areas(
                department="Management",
                title="Clinical Professor of International Business",
            ),
            ["International Business"],
        )

    def test_research_areas_free_text(self) -> None:
        areas = classify_teaching_areas(
            research_areas=(
                "Currency Investing Styles and Performance; Techniques of Exchange "
                "Rate Forecasting; Currency Hedging and Global Asset Portfolios"
            )
        )
        self.assertEqual(areas, ["Finance"])

    def test_multi_tag_when_multiple_fields_apply(self) -> None:
        areas = classify_teaching_areas(
            research_areas="Corporate Finance, Corporate Governance, Sports Economics"
        )
        self.assertEqual(areas, ["Finance", "Economics"])

    def test_inconsistent_department_naming_across_schools(self) -> None:
        # Different schools label the same discipline differently; both should
        # resolve to the same canonical category regardless of exact wording.
        self.assertEqual(
            classify_teaching_areas(department="Management and Organizations"),
            ["Management & Organizational Behavior"],
        )
        self.assertEqual(
            classify_teaching_areas(department="Strategic Management and Entrepreneurship"),
            ["Strategy", "Entrepreneurship"],
        )

    def test_junk_appended_to_department_does_not_break_match(self) -> None:
        # Observed real-world scraping artifact: next person's name glued on.
        areas = classify_teaching_areas(
            department=". Management and Organizations Jonathon Cummings"
        )
        self.assertEqual(areas, ["Management & Organizational Behavior"])


class NavDumpGuardTests(unittest.TestCase):
    def test_site_nav_menu_glued_onto_title_is_discarded(self) -> None:
        # Observed real-world scraping artifact (UCLA Anderson): the entire
        # site nav, including every department name in the school, ends up
        # in the title field. Trusting it would tag the person with nearly
        # every category. research_areas alone should still drive the result.
        nav_dump_title = (
            "Skip to Search Skip to Main Content Skip to Footer Links About "
            "Our Areas Accounting Behavioral Decision Making Finance Global "
            "Economics and Management Management and Organizations Marketing "
            "Strategy Real Estate Entrepreneurship Information Systems"
        )
        self.assertEqual(
            classify_teaching_areas(
                department=None,
                title=nav_dump_title,
                research_areas="Empirical finance",
            ),
            ["Finance"],
        )

    def test_genuinely_interdisciplinary_field_under_cap_is_kept(self) -> None:
        areas = classify_teaching_areas(
            research_areas="Strategy, Economics, Ethics, and Public Policy"
        )
        self.assertEqual(areas, ["Strategy", "Economics", "Public Policy"])


class JunkTextTests(unittest.TestCase):
    def test_nav_chrome_research_areas_produce_no_match(self) -> None:
        self.assertEqual(
            classify_teaching_areas(
                research_areas="Contact Us; Branding Guide; Kenan-Flagler MyKE; UBP Intranet"
            ),
            [],
        )

    def test_program_boilerplate_does_not_false_positive_on_keyword_substring(self) -> None:
        # "MS Business Analytics" contains "business analytics" (an Operations &
        # Analytics keyword) but is nav-menu boilerplate, not a real research area.
        self.assertEqual(
            classify_teaching_areas(
                research_areas=(
                    "MS Business Analytics MS Business Analytics: On-Campus "
                    "MS Business Analytics: Online"
                )
            ),
            [],
        )

    def test_unrelated_program_description_produces_no_match(self) -> None:
        self.assertEqual(
            classify_teaching_areas(
                research_areas=(
                    "MIT Executive MBA A 20-month executive MBA program for "
                    "mid-career professionals."
                )
            ),
            [],
        )

    def test_blank_input_produces_no_match(self) -> None:
        self.assertEqual(classify_teaching_areas(), [])


if __name__ == "__main__":
    unittest.main()
