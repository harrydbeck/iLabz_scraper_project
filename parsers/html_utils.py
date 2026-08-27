"""Shared HTML extraction helpers for faculty parsers."""

from __future__ import annotations

import re
from dataclasses import replace
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from models import EMAIL_IN_TEXT_REGEX, EMAIL_REGEX, FacultyRecord, find_emails, is_valid_email

NAME_CLASS_HINTS = ("name", "fullname", "person-name", "faculty-name", "profile-name")
TITLE_CLASS_HINTS = ("title", "rank", "position", "role", "job-title", "appointment")
RESEARCH_CLASS_HINTS = (
    "research",
    "interest",
    "expertise",
    "specialty",
    "bio",
    "professional-interest",
    "areas",
)

PROFILE_PATH_HINTS = (
    "faculty",
    "people",
    "person",
    "profile",
    "staff",
    "directory",
    "member",
    "bio",
    "expert",
)

# Paths/query fragments that look like listings, not individual people
PROFILE_HREF_DENYLIST = (
    "page=",
    "directory-",
    "facilities",
    "open-positions",
    "/news/",
    "/give/",
    "filter=",
    "search?",
    "?page=",
    "&page=",
    "/academic-areas",
    "/conferences/",
    "/seminars/",
    "/faculty/divisions",
    "/faculty/research",
    "/centers-programs",
)

# Hub path segments that look like person slugs but are not profiles
PROFILE_HUB_SLUGS = frozenset(
    {
        "academic-areas",
        "conferences",
        "seminars",
        "divisions",
        "research",
        "centers-programs",
        "directory",
        "faculty-directory",
        "all",
        "awards-honors",
        "voices",
        "in-memoriam",
        "faculty-voices",
        "browse",
        "browse-by",
    }
)

SUB_LISTING_PATH_HINTS = (
    "department",
    "faculty",
    "directory",
    "people",
    "staff",
    "school",
    "program",
)

SKIP_LINK_TEXT = {
    "home",
    "next",
    "previous",
    "back",
    "read more",
    "learn more",
    "view all",
    "contact",
    "apply",
    "login",
    "see profile",
    "view profile",
}

BAD_NAME_EXACT = {
    "faculty directory",
    "faculty & research",
    "faculty and research",
    "faculty research",
    "academic areas",
    "academic expertise",
    "academics + research",
    "academics and research",
    "media experts",
    "open positions",
    "contact us",
    "school profile",
    "areas of study",
    "tools & resources",
    "research news and insights",
    "research & publications",
    "departments and majors",
    "centers, institutes & labs",
    "tenured and tenure-track faculty",
    "tenured & tenure track",
    "full-time faculty",
    "part-time faculty",
    "directory",
    "404: page not found",
    "page not found",
    "audience menu",
    "search faculty",
    "footer social",
    "joint degrees",
    "specialized master’s",
    "specialized master's",
    "professional development",
    "research impact",
    "partner spotlight",
    "indianapolis campus",
    "bloomington campus",
    "top-ranked programs",
    "join the kelley alumni network",
    "accelerated degrees",
    "shared degree programs",
    "faculty & departments",
    "faculty and departments",
    "footer menu",
    "standing faculty",
    "standing",
    "secondary",
    "affiliated",
    "emeritus",
    "in memoriam",
    "full-time faculty",
    "part-time faculty",
    "programs & admissions",
    "programs and admissions",
    "admissions menu",
    # Profile section headings commonly mistaken for person names
    "research expertise",
    "industry expertise",
    "awards and honors",
    "awards & honors",
    "google scholar",
    "faculty voices",
    "browse by",
    "expertise",
    "publications",
    "selected publications",
    "news events directory give contact",
    # McCombs SPA shell titles
    "faculty - web profile",
    "faculty – web profile",
    "faculty — web profile",
    "web profile",
    "faculty type",
    "all faculty",
    "tenured and tenure track",
    "tenured and tenure-track",
}

BAD_NAME_CONTAINS = (
    "school of business",
    "university of",
    "skip to",
    "cookie",
    "privacy",
    "accessibility",
    "alumni network",
    "top-ranked",
    "career services",
    "learn more about",
    "kelley alumni",
    "degree programs",
    "shared degree",
    "footer menu",
    "memoriam",
    "faculty list",
    "programs & admissions",
    "programs and admissions",
    "admissions menu",
    "academic areas",
    "academic expertise",
    "research expertise",
    "industry expertise",
    "awards and honors",
    "awards & honors",
    "google scholar",
    "faculty voices",
    "browse by",
    "web profile",
    "faculty type",
    "all faculty tenured",
    "tenure track professional emeritus",
    "skip to search",
    "skip to main",
    "skip to footer",
    "footer links",
)

TITLE_KEYWORDS = (
    "professor",
    "lecturer",
    "instructor",
    "dean",
    "chair",
    "fellow",
    "director",
    "faculty",
    "adjunct",
    "emeritus",
    "scholar",
    "reader",
    "manager",
    "coordinator",
    "assistant director",
    "fixed-term",
)
# Longest-first so a shorter keyword can't win a substring race against a
# longer one that also matches — precomputed once rather than re-sorted on
# every _title_keyword_match call (a hot path, called per node per page).
_TITLE_KEYWORDS_BY_LENGTH = sorted(TITLE_KEYWORDS, key=len, reverse=True)

DEPARTMENT_HINTS = (
    "department",
    "finance",
    "accounting",
    "marketing",
    "management",
    "economics",
    "operations",
    "strategy",
    "international business",
    "business law",
    "business law & ethics",
    "information systems",
    "accounting and information systems",
    "supply chain management",
    "entrepreneurship",
    "decision technologies",
    "operations & decision technologies",
    "public policy",
    "business economics",
    "business economics & public policy",
    "management and entrepreneurship",
    "management and organizations",
    "management science",
    "statistics",
    "real estate",
    "hospitality business",
)

# Nav / chrome / contact lines that must never become research_areas
BAD_RESEARCH_CONTAINS = (
    "header experience",
    "experience stern",
    "current students menu",
    "footer social",
    "degree programs",
    "undergraduate programs",
    "cookie",
    "privacy policy",
    "skip to",
    "expand all",
    "what courses do you teach",
    "why should a student",
    "audience menu",
    "search faculty",
    "view/download",
    "joined stern",
    "faculty & research news",
    "menu faculty",
    "make a gift",
    "your support makes",
    "stern education possible",
    "show all",
    "hide all",
    "courses taught",
    "academic background",
    "related news",
    "center for marketing solutions",
    "corporate partners",
    "news media mentions",
    "media experts",
    "featured speakers",
    "georgetown university",
    "personal website",
    "kaufman management center",
    "leonard n. stern",
    "give to",
    "donate",
    "apply now",
    "request info",
    "subscribe",
    "alumni events",
    "alumni resources",
    "alumni alumni",
    "stay connected",
    "hariri building",
    "explore shared degrees",
    "learn more about this ranking",
    "accelerated degrees",
    "programs & admissions",
    "admissions menu",
    "programs and admissions",
    "skip profile details",
    "footer menu",
    "all departments",
    "faculty type",
    "last name",
    "results for",
    "name ×",
    "tenured and tenure track",
)

DEPARTMENT_CLASS_HINTS = ("department", "dept", "academic-area", "academic-unit")
RESEARCH_LABEL_HINTS = (
    "research interest",
    "professional interest",
    "area of expertise",
    "areas of expertise",
    "area of interest",
    "areas of interest",
    "expertise",
    "specialt",
)

# College/school/institution labels — never use these as a faculty member's department
SCHOOL_OR_COLLEGE_HINTS = (
    "school of business",
    "business school",
    "college of business",
    "school of",
    "college of",
    "university",
    "institute of technology",
)

LABEL_PATTERNS = {
    "title": re.compile(r"^(title|appointment|rank|position)\s*[:\-]\s*(.+)$", re.I),
    "department": re.compile(
        r"^(department|dept\.?|academic (?:area|unit)|academic department)\s*[:\-]\s*(.+)$",
        re.I,
    ),
    "email": re.compile(r"^(email|e-mail)\s*[:\-]\s*(.+)$", re.I),
    "research_areas": re.compile(
        r"^(research interests?|professional interests?|areas? of (?:expertise|interest)|"
        r"teaching (?:interests?|areas?)|expertise|specialt(?:y|ies))\s*[:\-]\s*(.+)$",
        re.I,
    ),
}


def extract_text(node) -> str:
    if node is None:
        return ""
    # Strip BOM/zero-width-no-break-space (U+FEFF) — it's not matched by \s
    # or str.strip(), so it otherwise passes straight through into scraped
    # text (observed on real Duke pages, e.g. "Sandeep Baliga ﻿ Chair...").
    text = node.get_text(" ", strip=True).replace("﻿", "")
    return re.sub(r"\s+", " ", text).strip()


def select_text(root, selector: str | None) -> str:
    if not selector:
        return ""
    node = root.select_one(selector)
    return extract_text(node) if node else ""


def select_email(root, selector: str | None) -> str:
    if not selector:
        return ""
    for node in root.select(selector):
        href = (node.get("href") or "").strip()
        if href.lower().startswith("mailto:"):
            return href.split(":", 1)[1].split("?")[0].strip()
        text = extract_text(node)
        emails = find_emails(text)
        if emails:
            return emails[0]
    return ""


def select_href(root, selector: str | None, page_url: str = "") -> str:
    if not selector:
        return ""
    node = root.select_one(selector)
    if node and node.get("href"):
        href = node["href"]
        return urljoin(page_url, href) if page_url else href
    return ""


# Rejects glued "Name Title Department" cards (common on McCombs). Hoisted
# to module level — is_plausible_person_name is a hot path (called per name
# candidate across every heading/link/card on every scraped page) and this
# was previously rebuilt as a fresh set literal on every single call.
_NAME_REJECT_TITLE_TOKENS = {
    "professor",
    "lecturer",
    "instructor",
    "dean",
    "chair",
    "fellow",
    "director",
    "adjunct",
    "emeritus",
    "clinical",
    "assistant",
    "associate",
    "senior",
    "visiting",
}


def is_plausible_person_name(text: str) -> bool:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned or EMAIL_IN_TEXT_REGEX.search(cleaned):
        return False
    lower = cleaned.lower().strip(" |,-")
    if lower in SKIP_LINK_TEXT or lower in BAD_NAME_EXACT:
        return False
    if any(part in lower for part in BAD_NAME_CONTAINS):
        return False
    if "|" in cleaned:
        return False
    words = [w for w in re.split(r"\s+", cleaned) if w]
    if not (2 <= len(words) <= 6):
        return False
    if any(char.isdigit() for char in cleaned):
        return False
    lower_words = {re.sub(r"[^a-z]", "", w.lower()) for w in words}
    if lower_words & _NAME_REJECT_TITLE_TOKENS:
        return False
    # Require at least one capitalized word-like token
    alpha_words = [w for w in words if re.search(r"[A-Za-z]", w)]
    if len(alpha_words) < 2:
        return False
    return True


def split_glued_faculty_heading(text: str) -> tuple[str, str, str]:
    """
    Split glued directory text like 'Soren Aandahl Lecturer Accounting'
    into (name, title, department).
    """
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return "", "", ""
    if is_plausible_person_name(cleaned):
        return cleaned, "", ""

    title_start = re.search(
        r"\b("
        r"(?:Adjunct |Clinical |Assistant |Associate |Asst\.? |Assoc\.? |Senior |Visiting )?"
        r"(?:Professor|Lecturer|Instructor|Dean|Chair|Fellow|Director)"
        r"(?: Emeritus| of Instruction| of Practice| Prof\.? Practice)?"
        r")\b",
        cleaned,
        re.I,
    )
    if not title_start:
        return "", "", ""

    name = cleaned[: title_start.start()].strip(" ,;-")
    rest = cleaned[title_start.start() :].strip()
    # Title is the matched rank; leftover often department
    title = title_start.group(1).strip()
    after = rest[len(title) :].strip(" ,;-")
    dept = after if after and looks_like_department(after) else ""
    if name and is_plausible_person_name(name):
        return name, title, dept
    # Name may still fail length checks; accept 2+ alpha tokens without title words
    name_words = name.split()
    if 2 <= len(name_words) <= 5 and not any(char.isdigit() for char in name):
        return name, title, dept
    return "", "", ""


def _title_keyword_match(text_lower: str) -> bool:
    """Match title keywords on word boundaries so 'directory' ≠ 'director'."""
    for keyword in _TITLE_KEYWORDS_BY_LENGTH:
        if re.search(rf"\b{re.escape(keyword)}\b", text_lower):
            return True
    return False


def looks_like_title(text: str) -> bool:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned or len(cleaned) > 120:
        return False
    lower = cleaned.lower()
    # Breadcrumbs / nav chrome (e.g. "Faculty All Faculty Profiles ›")
    if "›" in cleaned or "»" in cleaned or lower.count("faculty") >= 2:
        return False
    # Bio paragraphs mistakenly selected as title
    if any(
        marker in lower
        for marker in (
            " served as ",
            " prior to ",
            " she is ",
            " he is ",
            " her research ",
            " his research ",
            " joined the ",
            " holds a phd ",
            " received numerous ",
        )
    ):
        return False
    if lower in BAD_NAME_EXACT or any(part in lower for part in BAD_NAME_CONTAINS):
        # Allow titles that include department after a comma, e.g. "Assoc. Professor, Finance"
        if "," in cleaned and _title_keyword_match(lower) and len(cleaned) <= 80:
            return True
        return False
    return _title_keyword_match(lower)


def email_likely_belongs_to_name(email: str, name: str) -> bool:
    """
    True when the email local-part plausibly matches the person name.
    Rejects shared assistant/staff addresses (common on Sloan profiles).
    """
    if not is_valid_email(email) or not (name or "").strip():
        return False
    local = email.split("@", 1)[0].lower()
    local = re.sub(r"[^a-z0-9.]", "", local)
    if not local:
        return False

    # Opaque shared mailboxes / numbered staff aliases
    if re.fullmatch(r"[a-z]+\d{2,}", local):
        return False

    tokens = [
        re.sub(r"[^a-z]", "", t.lower())
        for t in re.split(r"\s+", name.strip())
        if re.sub(r"[^a-z]", "", t.lower())
    ]
    # Drop common particles / initials-only tokens for matching
    tokens = [t for t in tokens if len(t) > 1]
    if len(tokens) < 2:
        tokens = [re.sub(r"[^a-z]", "", t.lower()) for t in re.split(r"\s+", name.strip()) if t]
    if not tokens:
        return False

    first, last = tokens[0], tokens[-1]
    if first and first in local:
        return True
    if last and len(last) >= 3 and last in local:
        return True
    # first initial + last (jdoe, j.doe)
    if len(first) >= 1 and last and local.startswith(first[0]) and last in local:
        return True
    # last + first initial
    if last and local.startswith(last) and first and first[0] in local[len(last) :]:
        return True
    return False


def looks_like_person_name(text: str) -> bool:
    return is_plausible_person_name(text)


def looks_like_school_or_college(text: str) -> bool:
    """True for schools/colleges/institutions — not a faculty department."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return False
    lower = cleaned.lower()
    if any(hint in lower for hint in SCHOOL_OR_COLLEGE_HINTS):
        return True
    # Bare college/school brand names commonly stored in sources.csv
    if re.search(r"\b(school|college|university)\b", lower):
        return True
    return False


def looks_like_department(text: str) -> bool:
    """True for formal academic units, not schools or topical research lists."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned or looks_like_title(cleaned) or find_emails(cleaned):
        return False
    if looks_like_school_or_college(cleaned):
        return False
    lower = cleaned.lower().strip(" .")
    # Any list of topics is research interests, not a department name — check
    # this BEFORE the "ends with department" check below, since e.g. "Finance,
    # Accounting and Management Department" ends with "department" but is a
    # topic list, not a formal single-unit name.
    if "," in cleaned or ";" in cleaned:
        return False
    if lower.endswith(" department") or lower.endswith(" dept"):
        return True
    words = cleaned.split()
    if len(words) > 8:
        return False
    # Exact unit names (Finance, International Business, Operations & Decision Technologies)
    for hint in DEPARTMENT_HINTS:
        if lower == hint or lower == f"{hint} department":
            return True
    # Multi-word department labels only — avoid matching "finance" inside research topics
    for hint in DEPARTMENT_HINTS:
        if " " not in hint and "&" not in hint:
            continue
        if re.search(rf"(?:^| ){re.escape(hint)}(?:$| )", lower) and len(words) <= 6:
            return True
    return False


def looks_like_junk_text(text: str) -> bool:
    """Nav chrome, phone lines, FAQs, and other non-content noise."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return True
    lower = cleaned.lower()
    if any(part in lower for part in BAD_RESEARCH_CONTAINS):
        return True
    if re.match(r"^(phone|tel|telephone|fax|office|room|email)\b", lower):
        return True
    # US phone numbers, including (517) 884-8930 used on MSU Broad cards
    if re.search(
        r"(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b",
        cleaned,
    ):
        return True
    if re.fullmatch(r"[\d\s().+\-]{7,20}", cleaned):
        return True
    if re.search(r"\b[A-Z]{1,3}\s+\d{3,5}\b", cleaned) and len(cleaned) < 40:
        # Bare office codes like "HH 6100"
        return True
    # Accordion chrome glued to real fields
    if "departments" in lower and "courses" in lower:
        return True
    # Stern footer clusters often start with "Alumni Alumni Events..."
    if lower.startswith("alumni"):
        return True
    # Pagination chrome (MSU Broad directory pager)
    if "«" in cleaned or "»" in cleaned or "(current)" in lower:
        return True
    if re.search(r"\b\d+\s*\(current\)", lower):
        return True
    if re.fullmatch(r"[\d\s.…·•\-–—]+", cleaned) and any(ch.isdigit() for ch in cleaned):
        return True
    if len(cleaned) > 350:
        return True
    return False


def looks_like_research_interests(text: str) -> bool:
    """True for topical interests/expertise, not a department or school label."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned or looks_like_title(cleaned) or find_emails(cleaned):
        return False
    if looks_like_junk_text(cleaned):
        return False
    if looks_like_school_or_college(cleaned) or looks_like_department(cleaned):
        return False
    lower = cleaned.lower()
    if any(hint in lower for hint in RESEARCH_LABEL_HINTS):
        return True
    # Topic lists: commas/semicolons separating areas
    if cleaned.count(",") >= 1 or ";" in cleaned:
        return True
    words = cleaned.split()
    # Topical phrases that aren't academic units (allow shorter phrases like "Global strategy")
    return 2 <= len(words) <= 40


def choose_source_department(source_department: str) -> str:
    """Use sources.csv department only when it looks like a real academic department."""
    text = re.sub(r"\s+", " ", (source_department or "").strip())
    if not text or looks_like_school_or_college(text):
        return ""
    if looks_like_department(text):
        return text
    return ""


def labeled_fields(root) -> dict[str, str]:
    found: dict[str, str] = {}
    for node in root.find_all(["p", "li", "div", "span", "td", "th", "dt", "dd"]):
        text = extract_text(node)
        if not text or len(text) > 240:
            continue
        for field, pattern in LABEL_PATTERNS.items():
            match = pattern.match(text)
            if match and field not in found:
                value = match.group(2).strip()
                if field == "email":
                    emails = find_emails(value) or find_emails(text)
                    value = emails[0] if emails else value
                found[field] = value
    # also scan table rows Title/Email style
    for row in root.find_all("tr"):
        cells = [extract_text(c) for c in row.find_all(["th", "td"])]
        if len(cells) >= 2:
            key = cells[0].lower().rstrip(":")
            value = cells[1]
            if key in {"title", "appointment", "rank", "position"} and "title" not in found:
                found["title"] = value
            elif key in {"department", "dept", "academic area", "academic department", "academic unit"} and "department" not in found:
                found["department"] = value
            elif key in {"email", "e-mail"} and "email" not in found:
                emails = find_emails(value)
                found["email"] = emails[0] if emails else value
            elif any(hint in key for hint in ("interest", "expertise", "specialt", "teaching area")):
                if "department" not in key:
                    found.setdefault("research_areas", value)
            elif key.startswith("research") and "department" not in key:
                found.setdefault("research_areas", value)
    return found


def guess_name(container) -> str:
    candidates: list[str] = []
    for selector in ["h1", "h2", "h3", "h4", "strong", "a"]:
        for node in container.select(selector):
            text = extract_text(node)
            if not is_plausible_person_name(text):
                continue
            classes = " ".join(node.get("class", [])).lower()
            if any(hint in classes for hint in NAME_CLASS_HINTS) or selector in {"h1", "h2", "h3", "h4"}:
                candidates.append(text)
    return candidates[0] if candidates else ""


def guess_name_from_document_title(soup: BeautifulSoup) -> str:
    """Parse a person name from <title> / og:title when heading scrape fails."""
    candidates: list[str] = []
    title_tag = soup.find("title")
    if title_tag:
        candidates.append(extract_text(title_tag))
    og = soup.find("meta", attrs={"property": re.compile(r"^og:title$", re.I)})
    if og and og.get("content"):
        candidates.append(str(og["content"]))

    for raw in candidates:
        text = re.sub(r"\s+", " ", (raw or "").strip())
        if not text:
            continue
        for sep in (" | ", " – ", " — ", " - ", ", "):
            if sep in text:
                left = text.split(sep, 1)[0].strip()
                if is_plausible_person_name(left):
                    return left
        if is_plausible_person_name(text):
            return text
    return ""


def guess_name_from_email(email: str) -> str:
    """Derive a display name from first.last@… local parts when page names fail."""
    local = (email or "").split("@", 1)[0].strip().lower()
    if not re.fullmatch(r"[a-z]+(?:\.[a-z]+){1,2}", local):
        return ""
    candidate = " ".join(part.capitalize() for part in local.split("."))
    return candidate if is_plausible_person_name(candidate) else ""


def guess_title(container, name: str = "") -> str:
    labels = labeled_fields(container)
    if labels.get("title") and looks_like_title(labels["title"]):
        return labels["title"]

    for node in container.find_all(["span", "p", "div", "em", "small", "li", "h4", "h5"]):
        classes = " ".join(node.get("class", [])).lower()
        text = extract_text(node)
        if not text or text == name:
            continue
        if any(hint in classes for hint in TITLE_CLASS_HINTS) and looks_like_title(text):
            return text
        if looks_like_title(text) and len(text.split()) <= 16:
            return text
    return ""


def guess_email(container) -> str:
    for link in container.find_all("a", href=True):
        if link["href"].lower().startswith("mailto:"):
            return link["href"].split(":", 1)[1].split("?")[0].strip()
    text = container.get_text(" ", strip=True)
    matches = find_emails(text)
    for match in matches:
        if ".edu" in match.lower():
            return match
    return matches[0] if matches else ""


def guess_department(container, fallback: str = "") -> str:
    labels = labeled_fields(container)
    if labels.get("department") and looks_like_department(labels["department"]):
        return labels["department"]

    for node in container.find_all(["div", "p", "span", "section", "li", "td"]):
        classes = " ".join(node.get("class", [])).lower()
        if any(hint in classes for hint in DEPARTMENT_CLASS_HINTS):
            text = extract_text(node)
            if looks_like_department(text):
                return text
    return choose_source_department(fallback)


def guess_research_areas(container, *, name: str = "", title: str = "", department: str = "") -> str:
    """Return research/teaching interests only — never department/school names."""
    from_heading = _research_from_section_heading(container)
    if from_heading:
        return from_heading

    labels = labeled_fields(container)
    labeled = labels.get("research_areas", "")
    if labeled and looks_like_research_interests(labeled):
        return labeled

    candidates: list[str] = []
    for node in container.find_all(["div", "p", "span", "section", "li", "td"]):
        classes = " ".join(node.get("class", [])).lower()
        text = extract_text(node)
        if not text or text in {name, title, department}:
            continue
        if looks_like_junk_text(text):
            continue
        if looks_like_title(text) or find_emails(text) or looks_like_school_or_college(text):
            continue
        if looks_like_department(text):
            continue
        # Prefer nodes explicitly marked as interest/expertise (avoid broad "research" chrome)
        if any(hint in classes for hint in ("interest", "expertise", "specialty", "professional-interest")):
            if looks_like_research_interests(text):
                return text
        if "research" in classes and "interest" in classes and looks_like_research_interests(text):
            return text
        if looks_like_research_interests(text):
            candidates.append(text)

    # Prefer mid-length topical candidates (longest often = whole-page nav scrape)
    if candidates:
        reasonable = [c for c in candidates if 8 <= len(c) <= 300]
        pool = reasonable or candidates
        return min(pool, key=lambda c: abs(len(c) - 80)) if len(pool) > 3 else max(pool, key=len)
    return ""


_RESEARCH_SECTION_HEADING_RE = re.compile(
    r"^(research interests?|professional interests?|areas? of (?:expertise|interest)|expertise)$",
    re.I,
)
_RESEARCH_INTERESTS_BARE_TEXT_RE = re.compile(r"^\s*Research Interests?\s*$", re.I)


def _research_from_section_heading(container) -> str:
    """Pull bullet/paragraph lists under 'Research Interests' style headings."""
    # Exact heading match first
    for heading in container.find_all(["h2", "h3", "h4", "h5", "strong", "dt", "div", "span", "p", "legend"]):
        heading_text = extract_text(heading)
        if not _RESEARCH_SECTION_HEADING_RE.match(heading_text.strip(" :")):
            continue
        items = _list_items_after(heading)
        if items:
            return "; ".join(items)

    # Stern accordion labels sometimes wrap or sit as bare text nodes
    for node in container.find_all(string=_RESEARCH_INTERESTS_BARE_TEXT_RE):
        heading = node.parent
        if heading is None:
            continue
        items = _list_items_after(heading)
        if items:
            return "; ".join(items)

    return ""


def _list_items_after(heading) -> list[str]:
    items: list[str] = []
    sibling = heading.find_next_sibling()
    steps = 0
    while sibling is not None and steps < 8:
        steps += 1
        if sibling.name in {"ul", "ol"}:
            for li in sibling.find_all("li", recursive=False):
                text = extract_text(li)
                if text and looks_like_research_interests(text):
                    items.append(text)
            if items:
                return items
        if sibling.name in {"p", "div", "section"}:
            nested = sibling.find(["ul", "ol"])
            if nested:
                for li in nested.find_all("li", recursive=False):
                    text = extract_text(li)
                    if text and looks_like_research_interests(text):
                        items.append(text)
                if items:
                    return items
            text = extract_text(sibling)
            if text and looks_like_research_interests(text) and len(text) <= 220:
                items.append(text)
                return items
        sibling = sibling.find_next_sibling()

    # Next list anywhere shortly after the heading in document order
    nxt_list = heading.find_next(["ul", "ol"])
    if nxt_list:
        for li in nxt_list.find_all("li", recursive=False):
            text = extract_text(li)
            if text and looks_like_research_interests(text):
                items.append(text)
            if len(items) >= 12:
                break
    return items


def extract_profile_record(
    soup: BeautifulSoup,
    profile_url: str,
    profile_cfg: dict,
    *,
    source_url: str,
    source_type: str,
    institution: str,
    department: str,
    notes: str,
    date_collected: str,
) -> dict[str, str]:
    """Extract faculty fields from a profile page."""
    labels = labeled_fields(soup)

    name = select_text(soup, profile_cfg.get("name")) or guess_name(soup)
    # Only fall back to headings when we do not already have a plausible name
    if not is_plausible_person_name(name):
        for heading in soup.select("h1, h2, h3"):
            text = extract_text(heading)
            if is_plausible_person_name(text):
                name = text
                break
    if not is_plausible_person_name(name):
        name = guess_name_from_document_title(soup)

    title = (
        select_text(soup, profile_cfg.get("title"))
        or labels.get("title", "")
        or guess_title(soup, name=name)
    )
    title = _clean_title_text(title, name=name)
    email = (
        select_email(soup, profile_cfg.get("email"))
        or labels.get("email", "")
        or guess_email(soup)
    )
    # Drop staff/assistant mailboxes that do not match the person name
    if email and name and not email_likely_belongs_to_name(email, name):
        email = ""
    # McCombs SPA shells leave chrome titles; recover first.last from mailto
    if not is_plausible_person_name(name) and email:
        name = guess_name_from_email(email)
        if name and "name_from_email" not in notes:
            notes = f"{notes}; name_from_email".strip("; ")

    source_dept = choose_source_department(department)
    page_department = (
        select_text(soup, profile_cfg.get("department"))
        or labels.get("department", "")
        or guess_department(soup)
    )
    dept = _normalize_department(page_department or source_dept, name=name, title=title)
    # Stern/bios: prefer explicit Research Interests section over CSS (often site chrome)
    research_areas = _research_from_section_heading(soup)
    if not research_areas:
        research_areas = select_text(soup, profile_cfg.get("research_areas"))
    if research_areas and not looks_like_research_interests(research_areas):
        research_areas = ""
    research_areas = (
        research_areas
        or labels.get("research_areas", "")
        or guess_research_areas(soup, name=name, title=title, department=dept)
    )
    research_areas = _normalize_research_areas(research_areas, name=name, title=title, department=dept)

    if not is_plausible_person_name(name):
        name = ""
    if title and not looks_like_title(title):
        title = ""

    return _build_record_row(
        name=name,
        title=title,
        institution=institution,
        department=dept,
        email=email,
        research_areas=research_areas,
        source_url=source_url,
        source_type=source_type,
        date_collected=date_collected,
        notes=f"{notes}; profile_url={profile_url}".strip("; "),
    )


def extract_listing_records(
    soup: BeautifulSoup,
    page_url: str,
    listing_cfg: dict,
    *,
    source_type: str,
    institution: str,
    department: str,
    notes: str,
    date_collected: str,
) -> list[FacultyRecord]:
    """Extract faculty rows directly from a directory listing page."""
    records: list[FacultyRecord] = []
    seen_keys: set[tuple[str, str]] = set()

    containers: list = []
    container_sel = listing_cfg.get("container")
    heading_sel = listing_cfg.get("card_heading")

    card_heads: list = []
    if heading_sel:
        for heading in soup.select(heading_sel):
            name = extract_text(heading)
            if not is_plausible_person_name(name):
                glued_name, _, _ = split_glued_faculty_heading(name)
                if not glued_name:
                    continue
            container = _faculty_card_container(heading, name)
            containers.append(container)
            card_heads.append(heading)
    elif container_sel:
        containers = list(soup.select(container_sel))
        card_heads = [None] * len(containers)
    else:
        return []

    for container, heading_node in zip(containers, card_heads):
        glued_title = ""
        glued_dept = ""
        name = select_text(container, listing_cfg.get("name")) or guess_name(container)
        if heading_node is not None:
            heading_name = extract_text(heading_node)
            if is_plausible_person_name(heading_name):
                name = heading_name
            else:
                split_name, glued_title, glued_dept = split_glued_faculty_heading(heading_name)
                if split_name:
                    name = split_name
        elif heading_sel:
            heading = container.select_one(heading_sel)
            if heading:
                heading_name = extract_text(heading)
                if is_plausible_person_name(heading_name):
                    name = heading_name
                else:
                    split_name, glued_title, glued_dept = split_glued_faculty_heading(heading_name)
                    if split_name:
                        name = split_name

        # Wharton-style: "Name, Title..., Email addr@edu"
        inline_name, inline_title, inline_email = _parse_inline_faculty_line(extract_text(container))
        if not is_plausible_person_name(name) and inline_name:
            name = inline_name

        if not is_plausible_person_name(name):
            # Last chance: glue-split whatever we have
            split_name, g_title, g_dept = split_glued_faculty_heading(name)
            if split_name:
                name = split_name
                glued_title = glued_title or g_title
                glued_dept = glued_dept or g_dept

        if not is_plausible_person_name(name):
            continue

        title = select_text(container, listing_cfg.get("title")) or guess_title(container, name=name)
        # If title selector grabbed the whole card text, try next sibling paragraphs
        if not looks_like_title(title):
            title = ""
            for sib in container.find_all(["p", "div", "span", "li"]):
                text = extract_text(sib)
                if text and text != name and looks_like_title(text):
                    title = text
                    break
        if not looks_like_title(title) and inline_title:
            title = inline_title
        if not looks_like_title(title) and glued_title:
            title = glued_title

        # Prefer mailto inside a tight card; ignore page-wide filter chrome
        email = ""
        if listing_cfg.get("skip_shared_page_email"):
            email = ""
        elif listing_cfg.get("email"):
            email = select_email(container, listing_cfg.get("email"))
        if not email and not listing_cfg.get("skip_shared_page_email"):
            # Only accept emails found near the person heading (same small container)
            card_text = extract_text(container)
            if len(card_text) < 400:
                email = guess_email(container) or inline_email
            else:
                email = inline_email
        if email and name and not email_likely_belongs_to_name(email, name):
            email = ""

        source_dept = choose_source_department(department)
        page_department = select_text(container, listing_cfg.get("department")) or ""
        if page_department and not looks_like_department(page_department):
            page_department = ""
        if not page_department and glued_dept:
            page_department = glued_dept
        if not page_department:
            page_department = guess_department(container)

        # Skip listing research when config disables it (avoid nav/filter chrome)
        research_areas = ""
        if listing_cfg.get("research_areas"):
            research_areas = select_text(container, listing_cfg.get("research_areas")) or ""
            if research_areas and not looks_like_research_interests(research_areas):
                research_areas = ""
        # Prefer the heading's own href first so wide cards don't reuse one shared profile link
        profile_url = ""
        href_pattern = listing_cfg.get("profile_link_pattern")
        if heading_node is not None and getattr(heading_node, "name", "") == "a":
            href = heading_node.get("href")
            if href and is_profile_href(href, page_url, href_pattern):
                profile_url = urljoin(page_url, href)
        if not profile_url:
            profile_url = select_href(container, listing_cfg.get("profile_link"), page_url)
            if profile_url and href_pattern and not is_profile_href(profile_url, page_url, href_pattern):
                profile_url = ""
        if not profile_url:
            profile_url = _guess_profile_url(container, page_url, href_pattern)

        # Split "Rank, Department" (and Miami-style "..., Management Science") titles
        if title and "," in title:
            parts = [p.strip() for p in title.split(",") if p.strip()]
            if len(parts) >= 2:
                left, right = parts[0], parts[-1]
                simple_rank = bool(
                    re.match(
                        r"^(?:Adjunct |Clinical |Assistant |Associate |Asst\.? |Assoc\.? )?"
                        r"(?:Professor|Lecturer|Instructor|Dean|Chair|Fellow)"
                        r"(?: Emeritus| Prof\.? Practice)?$",
                        left,
                        re.I,
                    )
                )
                if right and looks_like_department(right) and not looks_like_school_or_college(right):
                    if not page_department:
                        page_department = right
                    if simple_rank or looks_like_title(left):
                        title = left

        title = _clean_title_text(title, name=name, email=email)

        # Kelley: professional interests often live in an adjacent column/sibling
        if heading_node is not None and (not page_department or not research_areas):
            adj_dept, adj_research = _adjacent_column_fields(heading_node)
            if adj_dept and not page_department:
                page_department = adj_dept
            if adj_research and not research_areas and not listing_cfg.get("skip_research_guess"):
                research_areas = adj_research

        # Classify remaining card lines as department or research interests
        leftover_research: list[str] = []
        if not listing_cfg.get("skip_research_guess"):
            for sib in container.find_all(["p", "div", "span", "td", "li"]):
                text = extract_text(sib)
                if not text or text in {name, title} or looks_like_title(text) or find_emails(text):
                    continue
                if looks_like_junk_text(text) or looks_like_school_or_college(text):
                    continue
                if looks_like_department(text):
                    if not page_department:
                        page_department = text
                    continue
                if looks_like_research_interests(text):
                    leftover_research.append(text)

            # Line-based fallback (Kelley packs name/title and interests into separate cells/lines)
            if not page_department or not leftover_research:
                for line in _card_lines(container, name=name, title=title, email=email):
                    if looks_like_junk_text(line) or looks_like_school_or_college(line):
                        continue
                    if looks_like_department(line):
                        if not page_department:
                            page_department = line
                        continue
                    if looks_like_research_interests(line):
                        leftover_research.append(line)

            if not research_areas or not looks_like_research_interests(research_areas):
                research_areas = max(leftover_research, key=len) if leftover_research else ""
            if not research_areas:
                research_areas = guess_research_areas(
                    container, name=name, title=title, department=page_department or source_dept
                )

        dept = _normalize_department(page_department or source_dept, name=name, title=title)
        research_areas = _normalize_research_areas(
            research_areas, name=name, title=title, department=dept
        )

        row = _build_record_row(
            name=name,
            title=title,
            institution=institution,
            department=dept,
            email=email,
            research_areas=research_areas,
            source_url=page_url,
            source_type=source_type,
            date_collected=date_collected,
            notes=(f"{notes}; profile_url={profile_url}".strip("; ") if profile_url else notes),
        )
        record = FacultyRecord.from_row(row)
        key = (record.name.lower(), (record.email or profile_url or record.title).lower())
        if key in seen_keys:
            continue
        seen_keys.add(key)
        records.append(record)

    return records


def _parse_inline_faculty_line(text: str) -> tuple[str, str, str]:
    """Parse 'Name, Title..., Email addr@edu' style list lines (Wharton Management)."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return "", "", ""
    emails = find_emails(cleaned)
    email = emails[0] if emails else ""
    working = cleaned
    for found in emails:
        working = working.replace(found, " ")
    working = re.sub(r"\bEmail\b", " ", working, flags=re.I)
    working = re.sub(r"\s+", " ", working).strip(" ,;-")
    if "," not in working:
        name = working if is_plausible_person_name(working) else ""
        return name, "", email
    name_part, rest = working.split(",", 1)
    name = name_part.strip()
    title = rest.strip(" ,;-")
    if not is_plausible_person_name(name):
        return "", "", email
    # Prefer a leading title-looking segment
    if title and not looks_like_title(title):
        for chunk in [c.strip() for c in title.split(",") if c.strip()]:
            if looks_like_title(chunk):
                title = chunk
                break
    if title and not looks_like_title(title):
        title = _clean_title_text(title, name=name, email=email)
    return name, title, email


def _build_record_row(
    *,
    name: str,
    title: str,
    institution: str,
    department: str,
    email: str,
    research_areas: str,
    source_url: str,
    source_type: str,
    date_collected: str,
    notes: str,
) -> dict[str, str]:
    email = (email or "").strip()
    if email.lower().startswith("mailto:"):
        email = email.split(":", 1)[1].split("?")[0].strip()

    confidence, review_reason = compute_confidence_and_flags(
        name=name,
        title=title,
        email=email,
    )

    record = FacultyRecord(
        name=name,
        title=title,
        institution=institution,
        department=department,
        email=email,
        research_areas=research_areas,
        source_url=source_url,
        source_type=source_type,
        date_collected=date_collected,
        notes=notes,
        confidence=confidence,
        review_reason=review_reason,
    )
    return record.to_row()


QUALITY_REVIEW_FLAGS = frozenset(
    {
        "missing_email",
        "invalid_email",
        "low_confidence_parse",
        "suspicious_name",
        "missing_name",
    }
)


def compute_confidence_and_flags(
    *,
    name: str,
    title: str,
    email: str,
    preserve_reasons: str = "",
) -> tuple[str, str]:
    """Compute confidence + quality review flags from current field values."""
    name = (name or "").strip()
    title = (title or "").strip()
    email = (email or "").strip()

    confidence = "high" if name and (email or title) else "medium"
    if not name or (not email and not title):
        confidence = "low"

    review_flags: list[str] = []
    if not is_valid_email(email):
        review_flags.append("invalid_email" if email else "missing_email")
    if confidence == "low":
        review_flags.append("low_confidence_parse")
    if name and not is_plausible_person_name(name):
        review_flags.append("suspicious_name")
    if not name:
        review_flags.append("missing_name")

    preserved = [
        part
        for part in (preserve_reasons or "").split("; ")
        if part and part not in QUALITY_REVIEW_FLAGS
    ]
    return confidence, "; ".join(review_flags + preserved)


def refresh_record_quality(record: FacultyRecord) -> FacultyRecord:
    """Recompute confidence/review flags after enrichment fills missing fields."""
    confidence, review_reason = compute_confidence_and_flags(
        name=record.name,
        title=record.title,
        email=record.email,
        preserve_reasons=record.review_reason,
    )
    return replace(record, confidence=confidence, review_reason=review_reason)


def _normalize_department(department: str, name: str = "", title: str = "") -> str:
    text = re.sub(r"\s+", " ", (department or "").strip())
    if not text or text in {name, title} or looks_like_title(text) or find_emails(text):
        return ""
    if looks_like_school_or_college(text):
        return ""
    # Keep only values that look like academic departments/units
    if not looks_like_department(text):
        return ""
    return text


def _normalize_research_areas(
    research_areas: str,
    name: str = "",
    title: str = "",
    department: str = "",
) -> str:
    text = re.sub(r"\s+", " ", (research_areas or "").strip())
    if not text or text in {name, title, department}:
        return ""
    if looks_like_junk_text(text):
        return ""
    if looks_like_title(text) or find_emails(text) or looks_like_school_or_college(text):
        return ""
    # Never copy a bare department name into research_areas
    if looks_like_department(text):
        return ""
    if department and text.lower() == department.lower():
        return ""
    if not looks_like_research_interests(text):
        return ""
    return text


def _card_lines(container, *, name: str = "", title: str = "", email: str = "") -> list[str]:
    """Split a faculty card into candidate department/interest lines."""
    raw = container.get_text("\n", strip=True) if container is not None else ""
    lines: list[str] = []
    skip = {name.strip().lower(), title.strip().lower(), email.strip().lower()}
    for line in raw.splitlines():
        text = re.sub(r"\s+", " ", line).strip(" |,-")
        if not text or text.lower() in skip:
            continue
        # Drop email/office crumbs from mixed title lines
        if email and email in text:
            text = text.replace(email, " ")
        for found in find_emails(text):
            text = text.replace(found, " ")
        text = re.sub(r"\b[A-Z]{1,3}\s+\d{3,5}\b", " ", text)
        text = re.sub(r"\b(Bloomington|Indianapolis)\b", " ", text, flags=re.I)
        text = re.sub(r"\s+", " ", text).strip(" |,-")
        if not text or text.lower() in skip or looks_like_title(text):
            continue
        if len(text) < 2 or len(text) > 350:
            continue
        lines.append(text)
    return lines


def _person_heading_count(node) -> int:
    if node is None:
        return 0
    return sum(
        1
        for h in node.find_all(["h2", "h3", "h4"])
        if is_plausible_person_name(extract_text(h))
    )


def _card_slice_from_heading(heading):
    """
    When faculty cards are flat siblings under one parent (common on MSU),
    build a temporary wrapper of the heading plus following siblings until the next person heading.
    """
    soup = BeautifulSoup("", "lxml")
    wrap = soup.new_tag("div")
    wrap.append(BeautifulSoup(str(heading), "lxml").find(heading.name))
    for sib in heading.next_siblings:
        if getattr(sib, "name", None) in {"h2", "h3", "h4"} and is_plausible_person_name(extract_text(sib)):
            break
        if getattr(sib, "name", None) is None:
            text = str(sib).strip()
            if text:
                span = soup.new_tag("span")
                span.string = text
                wrap.append(span)
            continue
        cloned = BeautifulSoup(str(sib), "lxml").find(sib.name)
        if cloned is not None:
            wrap.append(cloned)
    return wrap


def _faculty_card_container(heading, name: str):
    """Choose the smallest parent that still includes title/email/interests."""
    for candidate in (
        heading.find_parent("tr"),
        heading.find_parent("article"),
        heading.find_parent("li"),
        heading.parent,
    ):
        if candidate is not None and _person_heading_count(candidate) <= 1:
            container = candidate
            break
    else:
        return _card_slice_from_heading(heading)

    # Prefer a parent that also covers an adjacent interests column (Kelley)
    node = heading
    for _ in range(6):
        if node is None:
            break
        parent = getattr(node, "parent", None)
        if parent is None:
            break
        if _person_heading_count(parent) > 1:
            break
        text = extract_text(parent)
        sibling = node.find_next_sibling()
        sibling_text = extract_text(sibling) if sibling else ""
        covers_interests = bool(
            sibling_text
            and (
                looks_like_department(sibling_text)
                or looks_like_research_interests(sibling_text)
                or "," in sibling_text
            )
        )
        if covers_interests and parent:
            return parent
        if len(text) > len(name) + 5:
            container = parent
            if parent.name in {"tr", "article", "li", "section"} or covers_interests:
                return parent
        node = parent

    # Flat sibling layouts: parent may only be the heading itself
    if _person_heading_count(container) <= 1 and len(extract_text(container)) <= len(name) + 5:
        return _card_slice_from_heading(heading)
    return container


def _adjacent_column_fields(heading) -> tuple[str, str]:
    """Read Kelley-style adjacent column: department OR professional interests."""
    dept = ""
    research = ""
    node = heading
    for _ in range(6):
        if node is None:
            break
        sibling = node.find_next_sibling()
        if sibling is not None:
            # Don't accidentally eat the next faculty card
            if sibling.find(["h2", "h3", "h4"]):
                node = getattr(node, "parent", None)
                continue
            text = extract_text(sibling)
            if text and not looks_like_junk_text(text) and not looks_like_title(text):
                for line in _card_lines(sibling):
                    if looks_like_department(line) and not dept:
                        dept = line
                    elif looks_like_research_interests(line):
                        research = line if not research or len(line) > len(research) else research
                if not dept and looks_like_department(text):
                    dept = text
                if not research and looks_like_research_interests(text):
                    research = text
                if dept or research:
                    return dept, research
        node = getattr(node, "parent", None)
    return dept, research


def _clean_title_text(title: str, name: str = "", email: str = "") -> str:
    text = re.sub(r"\s+", " ", (title or "").strip())
    if not text:
        return ""
    if email:
        text = text.replace(email, " ")
    for found in find_emails(text):
        text = text.replace(found, " ")
    if name:
        text = text.replace(name, " ")
    text = re.sub(r"\s+", " ", text).strip(" ,;-|")
    # Prefer the leading title phrase
    if looks_like_title(text):
        # Cut trailing office codes like "HH 6100"
        text = re.split(r"\b[A-Z]{1,3}\s+\d{3,5}\b", text)[0].strip(" ,;-|")
        return text
    # Do not keep chrome just because a title keyword appears inside junk text
    return ""


def _guess_profile_url(container: Tag, page_url: str, href_pattern: str | None = None) -> str:
    for link in container.find_all("a", href=True):
        href = link["href"]
        if href.lower().startswith("mailto:"):
            continue
        if not is_profile_href(href, page_url, href_pattern):
            continue
        text = extract_text(link)
        if is_plausible_person_name(text) or href_pattern:
            return urljoin(page_url, href)
    return ""


def is_profile_href(href: str, base_url: str, href_pattern: str | None = None) -> bool:
    if not href or href.startswith("#") or href.lower().startswith(("mailto:", "javascript:", "tel:")):
        return False
    lower = href.lower()
    if any(lower.endswith(ext) for ext in (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".doc", ".docx")):
        return False

    absolute = urlparse(urljoin(base_url, href))
    absolute_url = urljoin(base_url, href)
    absolute_lower = absolute_url.lower()
    if any(token in absolute_lower for token in PROFILE_HREF_DENYLIST):
        # Allow /profile/person and /faculty/slug even when path contains "directory" elsewhere
        if "/profile/" not in absolute_lower and not re.search(r"/faculty/[a-z0-9\-]+/?$", absolute_lower):
            return False
        # Still reject pagination and directory-* hubs
        if "page=" in absolute_lower or "directory-" in absolute_lower or "facilities" in absolute_lower:
            return False

    parsed_base = urlparse(base_url)
    parsed_href = absolute
    if parsed_href.netloc and parsed_href.netloc != parsed_base.netloc:
        return False

    path = parsed_href.path.lower().rstrip("/")
    # Skip bare directory index pages (keep .../profile/?username=… person URLs)
    if path.endswith(("/faculty", "/directory", "/faculty-research", "/faculty-and-research/faculty-directory")):
        if not parsed_href.query:
            return False
    # Bare .../faculty-directory/profile without username is not a person page
    if path.endswith("/faculty-and-research/faculty-directory/profile") and "username=" not in absolute_lower:
        return False

    # Reject known hub slugs that otherwise match person-slug patterns
    slug = path.rsplit("/", 1)[-1] if path else ""
    if slug in PROFILE_HUB_SLUGS:
        return False

    if href_pattern:
        return bool(re.search(href_pattern, absolute_url, re.I))

    return any(hint in path for hint in PROFILE_PATH_HINTS)


def collect_profile_links(
    soup: BeautifulSoup,
    page_url: str,
    browser_cfg: dict | None = None,
) -> list[str]:
    """Collect likely faculty profile URLs from a directory page."""
    browser_cfg = browser_cfg or {}
    selector = browser_cfg.get("profile_links")
    href_pattern = browser_cfg.get("profile_link_pattern")
    require_person_text = bool(browser_cfg.get("require_person_link_text", True))
    links: list[str] = []

    anchors = soup.select(selector) if selector else soup.find_all("a", href=True)
    for anchor in anchors:
        href = anchor.get("href")
        if not href or not is_profile_href(href, page_url, href_pattern):
            continue
        text = extract_text(anchor)
        if require_person_text and not href_pattern:
            if not is_plausible_person_name(text):
                continue
        elif require_person_text and href_pattern:
            # Allow pattern matches even with short CTA text like "See profile"
            if text and not is_plausible_person_name(text) and text.lower() not in {
                "see profile",
                "view profile",
                "profile",
                "bio",
            }:
                # still keep if pattern is specific enough
                pass
        links.append(urljoin(page_url, href))

    seen: set[str] = set()
    unique: list[str] = []
    for link in links:
        normalized = link.split("#", 1)[0].rstrip("/")
        # Drop the listing page itself
        if normalized == page_url.rstrip("/"):
            continue
        if normalized not in seen:
            seen.add(normalized)
            unique.append(link)
    return unique


def collect_sub_listing_links(
    soup: BeautifulSoup,
    page_url: str,
    browser_cfg: dict | None = None,
) -> list[str]:
    """Collect department or subgroup listing pages from a top-level directory."""
    browser_cfg = browser_cfg or {}
    selector = browser_cfg.get("sub_listing_links")
    href_pattern = browser_cfg.get("sub_listing_pattern")
    exclude_tokens = [t.lower() for t in (browser_cfg.get("sub_listing_exclude") or [])]
    links: list[str] = []

    if not selector and not href_pattern:
        # Disabled by default — too many false positives
        return []

    if selector:
        for anchor in soup.select(selector):
            href = anchor.get("href")
            if href and _is_same_site_link(href, page_url):
                links.append(urljoin(page_url, href))
    else:
        for anchor in soup.find_all("a", href=True):
            href = anchor["href"]
            if not _is_same_site_link(href, page_url):
                continue
            absolute = urljoin(page_url, href)
            path = urlparse(absolute).path.lower()
            if href_pattern and not re.search(href_pattern, absolute, re.I):
                continue
            if any(hint in path for hint in SUB_LISTING_PATH_HINTS):
                links.append(absolute)

    seen: set[str] = set()
    unique: list[str] = []
    for link in links:
        normalized = link.split("#", 1)[0].rstrip("/")
        lower = normalized.lower()
        if exclude_tokens and any(token in lower for token in exclude_tokens):
            continue
        if normalized not in seen and normalized != page_url.rstrip("/"):
            seen.add(normalized)
            unique.append(link)
    return unique


def _is_same_site_link(href: str, base_url: str) -> bool:
    if not href or href.startswith("#") or href.lower().startswith(("mailto:", "javascript:", "tel:")):
        return False
    parsed_base = urlparse(base_url)
    parsed_href = urlparse(urljoin(base_url, href))
    return not parsed_href.netloc or parsed_href.netloc == parsed_base.netloc


def find_next_page_url(soup: BeautifulSoup, current_url: str, pagination_cfg: dict | None = None) -> str | None:
    pagination_cfg = pagination_cfg or {}
    next_selector = pagination_cfg.get("next")
    candidates: list[str] = []

    if next_selector:
        # Strip Playwright-only :has-text(...) tokens — BeautifulSoup/soupsieve cannot parse them
        safe_selector = re.sub(r":has-text\([^)]*\)", "", next_selector)
        safe_selector = re.sub(r",\s*,", ",", safe_selector).strip(" ,")
        if safe_selector:
            try:
                for link in soup.select(safe_selector):
                    href = link.get("href")
                    if href:
                        candidates.append(urljoin(current_url, href))
            except Exception:
                # Fall through to text/rel heuristics below
                pass
    if not candidates:
        for link in soup.find_all("a", href=True):
            text = extract_text(link).lower()
            rel = " ".join(link.get("rel", [])).lower()
            if rel == "next" or text in {"next", "next page", ">", "»"}:
                candidates.append(urljoin(current_url, link["href"]))

    for candidate in candidates:
        if candidate.rstrip("/") != current_url.rstrip("/"):
            return candidate
    return None
