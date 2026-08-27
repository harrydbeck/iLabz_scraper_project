"""Unit tests for core heuristics and merge logic."""

from __future__ import annotations

import unittest
from pathlib import Path

from dedupe import dedupe_exact, flag_duplicate_pairs
from models import FacultyRecord
from parsers.browser import dedupe_listing_records
from parsers.html_utils import is_plausible_person_name, is_profile_href
from parsers.manual import ManualImporter


class ListingDedupeTests(unittest.TestCase):
    def test_drops_true_duplicate_with_email(self) -> None:
        records = [
            FacultyRecord(name="Jane Doe", email="jane@nyu.edu", title="Professor"),
            FacultyRecord(name="Jane Doe", email="jane@nyu.edu", title="Professor"),
        ]
        self.assertEqual(len(dedupe_listing_records(records)), 1)

    def test_drops_true_duplicate_without_email_same_title_dept(self) -> None:
        records = [
            FacultyRecord(name="Jane Doe", title="Professor", department="Finance"),
            FacultyRecord(name="Jane Doe", title="Professor", department="Finance"),
        ]
        self.assertEqual(len(dedupe_listing_records(records)), 1)

    def test_keeps_distinct_same_named_people_without_email(self) -> None:
        # Two different people, same name, no email yet (pre-enrichment) —
        # must NOT silently collapse into one.
        records = [
            FacultyRecord(name="Jane Doe", title="Professor", department="Finance"),
            FacultyRecord(name="Jane Doe", title="Lecturer", department="Marketing"),
        ]
        self.assertEqual(len(dedupe_listing_records(records)), 2)


class DuplicatePairFlaggingTests(unittest.TestCase):
    def test_flags_similar_names_at_same_institution(self) -> None:
        records = [
            FacultyRecord(name="Jane Doe", institution="NYU"),
            FacultyRecord(name="Jane A. Doe", institution="NYU"),
        ]
        result = flag_duplicate_pairs(records)
        self.assertTrue(all(r.review_reason for r in result))

    def test_does_not_flag_distinct_names(self) -> None:
        records = [
            FacultyRecord(name="Jane Doe", institution="NYU"),
            FacultyRecord(name="John Smith", institution="NYU"),
        ]
        result = flag_duplicate_pairs(records)
        self.assertTrue(all(not r.review_reason for r in result))

    def test_does_not_cross_flag_different_institutions(self) -> None:
        records = [
            FacultyRecord(name="Jane Doe", institution="NYU"),
            FacultyRecord(name="Jane Doe", institution="Rice"),
        ]
        result = flag_duplicate_pairs(records)
        self.assertTrue(all(not r.review_reason for r in result))

    def test_blank_names_are_skipped_without_crashing(self) -> None:
        records = [
            FacultyRecord(name="", institution="NYU"),
            FacultyRecord(name="Jane Doe", institution="NYU"),
        ]
        result = flag_duplicate_pairs(records)  # should not raise
        self.assertEqual(len(result), 2)


class NameFilterTests(unittest.TestCase):
    def test_accepts_person_names(self) -> None:
        self.assertTrue(is_plausible_person_name("Jane Q. Researcher"))
        self.assertTrue(is_plausible_person_name("José María López"))

    def test_rejects_nav_labels(self) -> None:
        self.assertFalse(is_plausible_person_name("Faculty Directory"))
        self.assertFalse(is_plausible_person_name("Programs & Admissions"))

    def test_rejects_glued_title_cards(self) -> None:
        self.assertFalse(is_plausible_person_name("Soren Aandahl Lecturer Accounting"))

    def test_split_glued_heading(self) -> None:
        from parsers.html_utils import split_glued_faculty_heading

        name, title, dept = split_glued_faculty_heading("Soren Aandahl Lecturer Accounting")
        self.assertEqual(name, "Soren Aandahl")
        self.assertTrue("Lecturer" in title)
        self.assertEqual(dept, "Accounting")


class CarlsonUrlFilterTests(unittest.TestCase):
    base = "https://carlsonschool.umn.edu/faculty-research/directory-tenured-tenure-track"

    def test_accepts_faculty_slug(self) -> None:
        pattern = r"/faculty/[a-z0-9\-]+/?$"
        self.assertTrue(
            is_profile_href(
                "/faculty/gediminas-adomavicius",
                self.base,
                pattern,
            )
        )

    def test_rejects_directory_hubs_and_pagination(self) -> None:
        pattern = r"/faculty/[a-z0-9\-]+/?$"
        self.assertFalse(
            is_profile_href(
                "/faculty-research/directory-tenured-tenure-track?page=2",
                self.base,
                pattern,
            )
        )
        self.assertFalse(
            is_profile_href(
                "/faculty-research/facilities",
                self.base,
                pattern,
            )
        )
        self.assertFalse(
            is_profile_href(
                "/faculty-research/directory-emeritus-faculty",
                self.base,
                pattern,
            )
        )


class DedupeMergeTests(unittest.TestCase):
    def test_prefers_row_with_email(self) -> None:
        listing = FacultyRecord(
            name="Ada Lovelace",
            institution="Example U",
            email="",
            confidence="high",
        )
        profile = FacultyRecord(
            name="Ada Lovelace",
            institution="Example U",
            email="ada@school.edu",
            research_areas="computing",
            confidence="medium",
        )
        kept, removed = dedupe_exact([listing, profile])
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].email, "ada@school.edu")
        self.assertEqual(len(removed), 1)


class ManualPlaceholderTests(unittest.TestCase):
    def test_skips_example_rows(self) -> None:
        self.assertTrue(
            ManualImporter._is_placeholder_row(
                {
                    "name": "Jane",
                    "institution": "Example University",
                    "email": "jane@example.edu",
                }
            )
        )
        self.assertFalse(
            ManualImporter._is_placeholder_row(
                {
                    "name": "Real Person",
                    "institution": "NYU",
                    "email": "real@stern.nyu.edu",
                }
            )
        )

    def test_row_with_extra_unescaped_comma_does_not_crash_import(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "manual_entries.csv"
            csv_path.write_text(
                "name,institution,email\n"
                "John Doe,MIT,john@mit.edu,extra,fields\n"
                "Jane Smith,NYU,jane@nyu.edu\n",
                encoding="utf-8",
            )
            records = ManualImporter().load(csv_path)  # should not raise
        names = {r.name for r in records}
        self.assertIn("John Doe", names)
        self.assertIn("Jane Smith", names)


class CompletenessGuardTests(unittest.TestCase):
    def test_overwrite_rules(self) -> None:
        from scrape import decide_master_overwrite

        self.assertTrue(decide_master_overwrite(incomplete=False, force_overwrite=False))
        self.assertFalse(decide_master_overwrite(incomplete=True, force_overwrite=False))
        self.assertTrue(decide_master_overwrite(incomplete=True, force_overwrite=True))

    def test_optional_source_flag(self) -> None:
        from scrape import source_is_optional

        self.assertIn(
            "optional",
            Path("sources.csv").read_text(encoding="utf-8").splitlines()[0].lower(),
        )
        self.assertTrue(source_is_optional({"optional": "yes"}))
        self.assertFalse(source_is_optional({"optional": "no"}))
        self.assertFalse(source_is_optional({}))

    def test_required_source_needs_browser(self) -> None:
        from scrape import required_source_needs_browser

        # A required source needing the browser -> True
        self.assertTrue(
            required_source_needs_browser(
                [{"browser": "yes", "optional": "no"}], force_browser=False
            )
        )
        # Only optional sources need the browser -> False (a browser crash
        # here shouldn't fail the whole run)
        self.assertFalse(
            required_source_needs_browser(
                [{"browser": "yes", "optional": "yes"}], force_browser=False
            )
        )
        # No source needs the browser at all -> False
        self.assertFalse(
            required_source_needs_browser(
                [{"browser": "no", "optional": "no"}], force_browser=False
            )
        )
        # --browser forces every non-manual source into browser mode
        self.assertTrue(
            required_source_needs_browser(
                [{"browser": "no", "optional": "no"}], force_browser=True
            )
        )


class NewSchoolProfileUrlTests(unittest.TestCase):
    """Sanity-check profile href patterns for newly added schools."""

    def test_fuqua_darden_rice_and_peers(self) -> None:
        self.assertTrue(
            is_profile_href(
                "/faculty/george-abercrombie",
                "https://www.fuqua.duke.edu/faculty-research/directory/all",
                r"/faculty/[a-z0-9\-]+/?$",
            )
        )
        self.assertFalse(
            is_profile_href(
                "/faculty-research/directory/all",
                "https://www.fuqua.duke.edu/faculty-research/directory/all",
                r"/faculty/[a-z0-9\-]+/?$",
            )
        )
        self.assertTrue(
            is_profile_href(
                "/faculty-research/directory/panos-markou",
                "https://www.darden.virginia.edu/faculty-research/directory",
                r"/faculty-research/directory/[a-z0-9\-]+/?$",
            )
        )
        self.assertFalse(
            is_profile_href(
                "/faculty-research/directory",
                "https://www.darden.virginia.edu/faculty-research/directory",
                r"/faculty-research/directory/[a-z0-9\-]+/?$",
            )
        )
        self.assertTrue(
            is_profile_href(
                "/person/utpal-dholakia",
                "https://business.rice.edu/faculty",
                r"/person/[a-z0-9\-]+/?$",
            )
        )
        self.assertFalse(
            is_profile_href(
                "/faculty",
                "https://business.rice.edu/faculty",
                r"/person/[a-z0-9\-]+/?$",
            )
        )
        self.assertTrue(
            is_profile_href(
                "profile.aspx?facId=6491",
                "https://www.hbs.edu/faculty/Pages/browse.aspx",
                r"[Pp]rofile\.aspx\?facId=\d+",
            )
        )
        self.assertTrue(
            is_profile_href(
                "/faculty/directory/daron-acemoglu",
                "https://mitsloan.mit.edu/faculty/faculty-directory",
                r"/faculty/directory/[a-z0-9\-]+/?$",
            )
        )
        self.assertTrue(
            is_profile_href(
                "/faculty/people/modupe-akinola",
                "https://business.columbia.edu/directory/faculty",
                r"/faculty/people/[a-z0-9\-]+/?$",
            )
        )
        self.assertFalse(
            is_profile_href(
                "/faculty/divisions",
                "https://business.columbia.edu/directory/faculty",
                r"/faculty/people/[a-z0-9\-]+/?$",
            )
        )
        self.assertFalse(
            is_profile_href(
                "/faculty/",
                "https://haas.berkeley.edu/faculty/",
                r"/faculty/[a-z0-9\-]+/?$",
            )
        )
        mccombs_pat = (
            r"/faculty-and-research/faculty-directory/"
            r"(?:profile/\?username=[A-Za-z0-9_\.\-]+|[a-z0-9\-]+/?$)"
        )
        self.assertTrue(
            is_profile_href(
                "/faculty-and-research/faculty-directory/profile/?username=almazana",
                "https://www.mccombs.utexas.edu/faculty-and-research/faculty-directory/",
                mccombs_pat,
            )
        )
        self.assertTrue(
            is_profile_href(
                "/faculty-and-research/faculty-directory/profile/?username=ashish.agarwal",
                "https://www.mccombs.utexas.edu/faculty-and-research/faculty-directory/",
                mccombs_pat,
            )
        )
        self.assertTrue(
            is_profile_href(
                "/faculty-and-research/faculty-directory/andres-almazan/",
                "https://www.mccombs.utexas.edu/faculty-and-research/faculty-directory/",
                mccombs_pat,
            )
        )
        self.assertFalse(
            is_profile_href(
                "/faculty-and-research/faculty-directory/",
                "https://www.mccombs.utexas.edu/faculty-and-research/faculty-directory/",
                mccombs_pat,
            )
        )

    def test_rejects_academic_hub_names(self) -> None:
        self.assertFalse(is_plausible_person_name("Academic Areas"))
        self.assertFalse(is_plausible_person_name("Academic Expertise"))
        self.assertFalse(is_plausible_person_name("Academics + Research"))
        self.assertFalse(is_plausible_person_name("Research Expertise"))
        self.assertFalse(is_plausible_person_name("Industry Expertise"))
        self.assertFalse(is_plausible_person_name("Awards and Honors"))
        self.assertFalse(is_plausible_person_name("Google Scholar"))
        self.assertFalse(is_plausible_person_name("Faculty Voices"))
        self.assertFalse(is_plausible_person_name("Browse By"))
        self.assertFalse(is_plausible_person_name("Faculty - Web Profile"))


class TitleHeuristicTests(unittest.TestCase):
    def test_directory_is_not_director(self) -> None:
        from parsers.html_utils import looks_like_title

        self.assertFalse(looks_like_title("News Events Directory Give Contact"))
        self.assertTrue(looks_like_title("Associate Professor of Finance"))
        self.assertTrue(looks_like_title("Director of MBA Programs"))
        self.assertFalse(looks_like_title("Faculty All Faculty Profiles ›"))
        self.assertFalse(
            looks_like_title(
                "Faculty Type All Faculty Tenured and Tenure Track Professional Emeritus"
            )
        )
        self.assertFalse(
            looks_like_title(
                "Professor Anderson served as a financial economist at the Securities & Exchange Commission."
            )
        )
        self.assertFalse(
            looks_like_title(
                "Skip to Search Skip to Main Content Skip to Footer Links About Column"
            )
        )

    def test_repeated_faculty_breadcrumb_without_chevron(self) -> None:
        # Regression: the "faculty" repeat-count check previously compared
        # against the original-case string instead of the lowercased one,
        # so it silently never matched (str.count is case-sensitive and
        # breadcrumb text is normally capitalized, e.g. "Faculty").
        from parsers.html_utils import looks_like_title

        self.assertFalse(looks_like_title("Faculty All Faculty Profiles"))


class DepartmentHeuristicTests(unittest.TestCase):
    def test_topic_list_ending_in_department_is_rejected(self) -> None:
        # Regression: the comma/semicolon "this is a topic list" rejection
        # ran AFTER the "ends with department" check, so a comma-separated
        # list that happened to end with the word "Department" was wrongly
        # accepted as a single formal department name.
        from parsers.html_utils import looks_like_department

        self.assertFalse(
            looks_like_department("Finance, Accounting and Management Department")
        )

    def test_genuine_single_unit_department_still_accepted(self) -> None:
        from parsers.html_utils import looks_like_department

        self.assertTrue(looks_like_department("Finance Department"))
        self.assertTrue(looks_like_department("Management Department"))


class ExtractTextTests(unittest.TestCase):
    def test_strips_bom_character(self) -> None:
        # Regression: U+FEFF (BOM/zero-width-no-break-space) is not matched
        # by \s or str.strip(), so it previously passed straight through —
        # observed for real on Duke pages, e.g.
        # "Sandeep Baliga ﻿ Chair, Managerial Economics...".
        from bs4 import BeautifulSoup

        from parsers.html_utils import extract_text

        soup = BeautifulSoup("<div>Sandeep Baliga ﻿ Chair, Department</div>", "lxml")
        result = extract_text(soup.find("div"))
        self.assertNotIn("﻿", result)
        self.assertEqual(result, "Sandeep Baliga Chair, Department")


class CleanTitleTests(unittest.TestCase):
    def test_drops_skip_nav_chrome(self) -> None:
        from parsers.html_utils import _clean_title_text

        self.assertEqual(
            _clean_title_text(
                "Skip to Search Skip to Main Content Skip to Footer Links About Column"
            ),
            "",
        )
        self.assertEqual(_clean_title_text("Associate Professor of Marketing"), "Associate Professor of Marketing")


class EmailNameMatchTests(unittest.TestCase):
    def test_accepts_matching_and_rejects_assistants(self) -> None:
        from parsers.html_utils import email_likely_belongs_to_name

        self.assertTrue(
            email_likely_belongs_to_name("ashish.agarwal@mccombs.utexas.edu", "Ashish Agarwal")
        )
        self.assertTrue(email_likely_belongs_to_name("nashford@mit.edu", "Nicholas A. Ashford"))
        self.assertFalse(email_likely_belongs_to_name("jessi71@mit.edu", "John S. Carroll"))
        self.assertFalse(email_likely_belongs_to_name("reisman@mit.edu", "Charles Angelucci"))
        self.assertFalse(email_likely_belongs_to_name("ieva@mit.edu", "Deborah L. Ancona"))


class OversharedEmailTests(unittest.TestCase):
    def test_clears_emails_seen_too_often(self) -> None:
        from scrape import clear_overshared_emails, scrub_mismatched_emails

        rows = [
            FacultyRecord(name="A One", institution="MIT", email="shared@mit.edu", confidence="high"),
            FacultyRecord(name="B Two", institution="MIT", email="shared@mit.edu", confidence="high"),
            FacultyRecord(name="C Three", institution="MIT", email="shared@mit.edu", confidence="high"),
            FacultyRecord(name="D Four", institution="MIT", email="dfour@mit.edu", confidence="high"),
        ]
        cleaned = clear_overshared_emails(rows, max_share=2)
        shared_left = [r for r in cleaned if r.email.lower() == "shared@mit.edu"]
        self.assertEqual(shared_left, [])
        self.assertEqual(sum(1 for r in cleaned if r.email == "dfour@mit.edu"), 1)

        mismatched = scrub_mismatched_emails(
            [
                FacultyRecord(
                    name="John S. Carroll",
                    institution="MIT",
                    email="jessi71@mit.edu",
                    confidence="high",
                )
            ]
        )
        self.assertEqual(mismatched[0].email, "")
        self.assertIn("mismatched_email", mismatched[0].review_reason)


class DocumentTitleNameTests(unittest.TestCase):
    def test_guess_name_from_title_tag(self) -> None:
        from bs4 import BeautifulSoup
        from parsers.html_utils import guess_name_from_document_title

        soup = BeautifulSoup(
            "<html><head><title>Ashish Agarwal - McCombs School of Business</title></head></html>",
            "lxml",
        )
        self.assertEqual(guess_name_from_document_title(soup), "Ashish Agarwal")

    def test_rejects_mccombs_shell_title(self) -> None:
        from bs4 import BeautifulSoup
        from parsers.html_utils import guess_name_from_document_title, guess_name_from_email

        soup = BeautifulSoup(
            "<html><head><title>Faculty - Web Profile</title></head></html>",
            "lxml",
        )
        self.assertEqual(guess_name_from_document_title(soup), "")
        self.assertEqual(guess_name_from_email("ashish.agarwal@mccombs.utexas.edu"), "Ashish Agarwal")
        self.assertEqual(guess_name_from_email("alpertm@mail.utexas.edu"), "")


class EnrichmentQualityTests(unittest.TestCase):
    def test_refresh_clears_low_confidence_after_email(self) -> None:
        from parsers.html_utils import refresh_record_quality

        record = FacultyRecord(
            name="Ravi Bansal",
            institution="Duke University",
            email="",
            confidence="low",
            review_reason="missing_email; low_confidence_parse",
        )
        record.email = "ravi.bansal@duke.edu"
        refreshed = refresh_record_quality(record)
        self.assertEqual(refreshed.confidence, "high")
        self.assertEqual(refreshed.review_reason, "")


class DedupeEmailIdentityTests(unittest.TestCase):
    def test_keeps_distinct_emails_despite_shared_bad_name(self) -> None:
        a = FacultyRecord(
            name="Research Expertise",
            institution="University of Texas at Austin",
            email="ashish.agarwal@mccombs.utexas.edu",
            confidence="high",
        )
        b = FacultyRecord(
            name="Research Expertise",
            institution="University of Texas at Austin",
            email="shiva.agarwal@mccombs.utexas.edu",
            confidence="high",
        )
        kept, removed = dedupe_exact([a, b])
        self.assertEqual(len(kept), 2)
        self.assertEqual(len(removed), 0)

    def test_still_dedupes_same_email(self) -> None:
        a = FacultyRecord(
            name="Ada Lovelace",
            institution="Example U",
            email="ada@school.edu",
            confidence="medium",
        )
        b = FacultyRecord(
            name="Ada Lovelace",
            institution="Example U",
            email="ada@school.edu",
            research_areas="computing",
            confidence="high",
        )
        kept, removed = dedupe_exact([a, b])
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].research_areas, "computing")
        self.assertEqual(len(removed), 1)


class McCombsShellProfileTests(unittest.TestCase):
    def test_shell_profile_recovers_name_from_email(self) -> None:
        from bs4 import BeautifulSoup
        from parsers.html_utils import extract_profile_record

        html = """
        <html><head><title>Faculty - Web Profile</title></head>
        <body>
          <h1>Faculty - Web Profile</h1>
          <a href="mailto:soren.aandahl@mccombs.utexas.edu">Email</a>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        row = extract_profile_record(
            soup,
            "https://www.mccombs.utexas.edu/faculty-and-research/faculty-directory/profile/?username=swa442",
            {"name": "h1", "title": "p", "email": "a[href^='mailto:']"},
            source_url="https://www.mccombs.utexas.edu/faculty-and-research/faculty-directory/",
            source_type="faculty_directory",
            institution="University of Texas at Austin",
            department="",
            notes="McCombs",
            date_collected="2026-08-04",
        )
        self.assertEqual(row["name"], "Soren Aandahl")
        self.assertEqual(row["email"], "soren.aandahl@mccombs.utexas.edu")
        self.assertIn("name_from_email", row["notes"])


if __name__ == "__main__":
    unittest.main()
