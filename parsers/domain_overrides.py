"""
Per-domain CSS selector overrides.

HTTP mode uses "listing" (+ optional "profile").
Browser mode uses "browser", "listing" and/or "profile", and "pagination".

browser.mode:
  - listing  -> extract cards from directory pages (fast; best when emails are on the list)
  - profiles -> visit each profile URL
  - hybrid   -> listing first, then visit profile_url when email/research is missing
"""

from __future__ import annotations

DOMAIN_OVERRIDES: dict[str, dict] = {
    # Miami Herbert — names/titles on directory; profile links often absent
    "www.herbert.miami.edu": {
        "browser": {
            "mode": "listing",
            "directory_wait": "h2, main, #main-content",
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
        },
        "listing": {
            "card_heading": "h2",
            "name": "h2 a, h2",
            "title": "p, .title, .position, span, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "skip_research_guess": True,
            "profile_link": "h2 a",
        },
        "profile": {
            "name": "h1, h2",
            "title": "p, [class*='title'], [class*='position']",
            "email": "a[href^='mailto:']",
            "department": "[class*='department']",
            "research_areas": "[class*='interest'], [class*='expertise']",
        },
    },
    # Indiana Kelley — directory cards include title, dept/unit, and professional interests
    "kelley.iu.edu": {
        "browser": {
            "mode": "listing",
            "directory_wait": "a[href*='profile.html?id=']",
            "wait_timeout_ms": 30000,
            "settle_ms": 1500,
            "profile_links": "a[href*='profile.html?id=']",
            "profile_link_pattern": r"profile\.html\?id=",
            "require_person_link_text": False,
        },
        "listing": {
            "card_heading": "h3",
            "name": "h3 a, h3, a[href*='profile.html?id=']",
            "title": "p, td, .title, .field-content",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "profile_link": "a[href*='profile.html?id=']",
            "profile_link_pattern": r"profile\.html\?id=",
        },
        "profile": {
            "name": "h1",
            "title": "li, p, [class*='title']",
            "email": "a[href^='mailto:']",
            "department": "[class*='department']",
            "research_areas": "[class*='interest'], [class*='research']",
        },
    },
    # South Carolina Moore — IB faculty list with profile links
    "sc.edu": {
        "listing": {
            "card_heading": "h4",
            "name": "h4 a, h4, a",
            "title": "p, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "profile_link": "a[href*='/directory/']",
            "profile_link_pattern": r"/directory/[a-z0-9_\-]+\.php",
        },
        "browser": {
            # Listing already has names/titles/emails; hybrid profile waits just time out
            "mode": "listing",
            "directory_wait": "h4, a[href*='/directory/'], main",
            "profile_links": "a[href*='/directory/']",
            "profile_link_pattern": r"/directory/[a-z0-9_\-]+\.php",
            "require_person_link_text": False,
        },
        "profile": {
            "name": "h2, h1",
            "title": "td",
            "email": "a[href^='mailto:']",
            "department": "",
            # SC profile FAQs are not research interests; leave blank unless labeled
            "research_areas": "",
        },
    },
    # Georgetown McDonough — faculty hub + /profiles/ pages
    "msb.georgetown.edu": {
        "browser": {
            "mode": "profiles",
            "directory_wait": "a[href*='/profiles/']",
            "wait_timeout_ms": 30000,
            "settle_ms": 1500,
            "goto_timeout_ms": 90000,
            "goto_retries": 3,
            "profile_links": "a[href*='/profiles/']",
            "profile_link_pattern": r"/profiles/[a-z0-9\-]+/?",
            "require_person_link_text": False,
            "profile_wait": "h1, a[href^='mailto:']",
            "follow_sub_listings": True,
            "max_sub_listings": 15,
            "sub_listing_links": "a[href*='/faculty-research/'], a[href*='/academic-areas/']",
            "sub_listing_exclude": [
                "open-positions",
                "behavioral-research-lab",
                "/news/",
                "/give/",
                "media-experts",
            ],
        },
        "listing": {
            "card_heading": "h2",
            "name": "h2 a, h2, a[href*='/profiles/']",
            "title": "p, span, li",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "profile_link": "a[href*='/profiles/']",
            "profile_link_pattern": r"/profiles/",
        },
        "profile": {
            "name": "h1",
            "title": (
                "[class*='appointment'], [class*='position'], [class*='rank'], "
                "[class*='job-title'], h2"
            ),
            "email": "a[href^='mailto:']",
            "department": "[class*='department'], [class*='area']",
            "research_areas": (
                "[class*='expertise'] li, [class*='research-interest'] li, "
                "[class*='interest'] li"
            ),
        },
    },
    # NYU Stern — listing shows appointment + academic department; research interests on bio pages
    "www.stern.nyu.edu": {
        "browser": {
            "mode": "hybrid",
            "directory_wait": "h2, .views-row, article, main",
            "max_pages": 30,
            "profile_links": "a[href*='/faculty/bio/']",
            "profile_link_pattern": r"/faculty/bio/[a-z0-9\-]+",
            "require_person_link_text": False,
            "profile_wait": "h1, a[href^='mailto:'], .field--name-field-research-interests",
        },
        "listing": {
            "card_heading": "h2",
            "name": "h2 a, h2",
            "title": "p, .field--name-field-appointment, .title",
            "email": "a[href^='mailto:']",
            "department": ".field--name-field-department, .department",
            "research_areas": ".field--name-field-research-interests, [class*='research-interest']",
            "profile_link": "a[href*='/faculty/bio/']",
            "profile_link_pattern": r"/faculty/bio/",
        },
        "profile": {
            "name": "h1, h2",
            "title": "li, .field--name-field-appointment, p",
            "email": "a[href^='mailto:']",
            "department": ".field--name-field-department, [class*='department']",
            # Avoid broad [class*='research'] — it matches Stern site header chrome
            "research_areas": (
                ".field--name-field-research-interests, "
                "[class*='research-interest'], [class*='research_interests']"
            ),
        },
        "pagination": {
            "next": "a[rel='next'], li.pager__item--next a, a[title*='next' i], .pager-next a",
        },
    },
    # MSU Broad — JS directory; often bot-blocked in headless. Mark optional in sources.csv.
    "broad.msu.edu": {
        "browser": {
            "mode": "profiles",
            "directory_wait": "a[href*='/profile/']",
            "wait_timeout_ms": 60000,
            "settle_ms": 3000,
            "scroll_to_load": True,
            "wait_min_matches": 3,
            "max_pages": 20,
            "profile_links": "a[href*='/profile/']",
            "profile_link_pattern": r"/profile/[a-z0-9_\-]+",
            "require_person_link_text": False,
            "follow_sub_listings": False,
            "click_before_wait": [
                "button:has-text('Faculty')",
                "label:has-text('Faculty')",
                "[data-value='faculty']",
                "input[value='Faculty']",
            ],
            "profile_wait": "h1, a[href^='mailto:']",
        },
        "listing": {
            "card_heading": "h2",
            "name": "h2 a, h2",
            "title": "li, p, span, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "skip_research_guess": True,
            "profile_link": "a[href*='/profile/']",
            "profile_link_pattern": r"/profile/",
        },
        "profile": {
            "name": "h1, [class*='name']",
            "title": "[class*='title'], [class*='position'], li, p",
            "email": "a[href^='mailto:']",
            "department": "[class*='department']",
            "research_areas": "[class*='interest'], [class*='expertise']",
        },
        "pagination": {
            "next": "a[rel='next'], a[aria-label*='Next' i], .pagination a.next, li.pager-next a",
        },
    },
    # Wharton Management — list items include title + email
    "mgmt.wharton.upenn.edu": {
        "browser": {
            "mode": "listing",
            "directory_wait": "main li a[href^='mailto:'], main ul li, main",
            "wait_timeout_ms": 25000,
            "settle_ms": 1000,
        },
        "listing": {
            "container": "main ul li, #content ul li, .entry-content ul li",
            "name": "a, strong, b",
            "title": "",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "profile_link": "a[href*='/faculty/'], a[href*='wharton.upenn.edu']",
        },
    },
    # UT McCombs — SPA profile shells title as "Faculty - Web Profile"; use hybrid so
    # directory link text supplies real names while profiles supply mailto emails.
    "www.mccombs.utexas.edu": {
        "browser": {
            "mode": "hybrid",
            "directory_wait": (
                "a[href*='faculty-directory/profile/?username='], "
                "a[href*='/faculty-and-research/faculty-directory/']"
            ),
            "wait_timeout_ms": 60000,
            "settle_ms": 2500,
            "scroll_to_load": True,
            "wait_min_matches": 10,
            "max_pages": 30,
            "goto_timeout_ms": 90000,
            "goto_retries": 3,
            "profile_links": (
                "a[href*='faculty-directory/profile/?username='], "
                "a[href*='/faculty-and-research/faculty-directory/']"
            ),
            "profile_link_pattern": (
                r"/faculty-and-research/faculty-directory/"
                r"(?:profile/\?username=[A-Za-z0-9_\.\-]+|[a-z0-9\-]+/?$)"
            ),
            "require_person_link_text": False,
            # Prefer mailto when present; don't block long on empty SPA shells
            "profile_wait": "a[href^='mailto:'], [class*='email']",
            "profile_settle_ms": 1200,
            "profile_wait_timeout_ms": 12000,
        },
        "listing": {
            "card_heading": (
                "a[href*='faculty-directory/profile/?username='], "
                "a[href*='/faculty-and-research/faculty-directory/']"
            ),
            "name": (
                "a[href*='faculty-directory/profile/?username='], "
                "a[href*='/faculty-and-research/faculty-directory/']"
            ),
            "title": "[class*='appointment'], [class*='position'], [class*='rank'], p",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "skip_research_guess": True,
            "skip_shared_page_email": True,
            "profile_link": (
                "a[href*='faculty-directory/profile/?username='], "
                "a[href*='/faculty-and-research/faculty-directory/']"
            ),
            "profile_link_pattern": (
                r"/faculty-and-research/faculty-directory/"
                r"(?:profile/\?username=[A-Za-z0-9_\.\-]+|[a-z0-9\-]+)"
            ),
        },
        "profile": {
            "name": "h1",
            "title": (
                "[class*='appointment'], [class*='position'], [class*='rank'], "
                "[class*='title'], p"
            ),
            "email": "a[href^='mailto:']",
            "department": "[class*='department']",
            "research_areas": (
                "[class*='research-area'] li, [class*='expertise'] li, "
                "[class*='interest'] li"
            ),
        },
        "pagination": {
            # Do not use Playwright-only :has-text here — soupsieve parses this selector
            "next": "a[rel='next'], a[aria-label*='Next' i], .pagination a.next, li.pager-next a, a.next",
        },
    },
    # Minnesota Carlson — person profiles at /faculty/{slug}
    # Directory pagination waits were freezing runs; keep waits short and prefer page-1 links.
    "carlsonschool.umn.edu": {
        "browser": {
            "mode": "profiles",
            "directory_wait": "a[href*='/faculty/'], main, h2, h3",
            "wait_timeout_ms": 12000,
            "settle_ms": 800,
            "scroll_to_load": True,
            "wait_min_matches": 5,
            "max_pages": 3,
            "goto_timeout_ms": 45000,
            "goto_retries": 2,
            "profile_links": "a[href*='/faculty/']",
            "profile_link_pattern": r"/faculty/[a-z0-9\-]+/?$",
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
            "profile_settle_ms": 500,
            "follow_sub_listings": False,
        },
        "listing": {
            "card_heading": "a[href*='/faculty/']",
            "name": "a[href*='/faculty/']",
            "title": "p, span, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "skip_research_guess": True,
            "profile_link": "a[href*='/faculty/']",
            "profile_link_pattern": r"/faculty/[a-z0-9\-]+",
        },
        "profile": {
            "name": "h1",
            "title": "p, li, [class*='title']",
            "email": "a[href^='mailto:']",
            "department": "[class*='department']",
            "research_areas": "[class*='expertise'], [class*='interest']",
        },
        "pagination": {
            "next": "a[rel='next'], a[title*='next' i], li.pager__item--next a, .pager-next a",
        },
    },
    # Harvard Business School — browse list + profile.aspx?facId=
    # Often bot/JS blocked in headless; keep optional in sources.csv until stable.
    "www.hbs.edu": {
        "browser": {
            "mode": "profiles",
            "directory_wait": (
                "a[href*='profile.aspx?facId='], a[href*='Profile.aspx?facId='], "
                "a[href*='facId=']"
            ),
            "wait_timeout_ms": 60000,
            "settle_ms": 3000,
            "scroll_to_load": True,
            "wait_min_matches": 3,
            "click_before_wait": [
                "button:has-text('Load More')",
                "a:has-text('Load More')",
            ],
            "profile_links": (
                "a[href*='profile.aspx?facId='], a[href*='Profile.aspx?facId='], "
                "a[href*='facId=']"
            ),
            "profile_link_pattern": r"[Pp]rofile\.aspx\?facId=\d+",
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
        },
        "listing": {
            "card_heading": "a[href*='profile.aspx?facId='], a[href*='Profile.aspx?facId=']",
            "name": "a[href*='profile.aspx?facId='], a[href*='Profile.aspx?facId=']",
            "title": "p, span, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "skip_research_guess": True,
            "profile_link": "a[href*='profile.aspx?facId='], a[href*='Profile.aspx?facId=']",
            "profile_link_pattern": r"[Pp]rofile\.aspx\?facId=\d+",
        },
        "profile": {
            "name": "h1",
            "title": "h2, [class*='title'], [class*='position'], p",
            "email": "a[href^='mailto:']",
            "department": "[class*='unit'], [class*='department']",
            "research_areas": "[class*='interest'], [class*='expertise'], [class*='research']",
        },
    },
    # UVA Darden — /faculty-research/directory/{slug} with emails on profile pages
    "www.darden.virginia.edu": {
        "browser": {
            "mode": "hybrid",
            "directory_wait": "a[href*='/faculty-research/directory/']",
            "wait_timeout_ms": 45000,
            "settle_ms": 2000,
            "scroll_to_load": True,
            "wait_min_matches": 5,
            "max_pages": 5,
            "profile_links": "a[href*='/faculty-research/directory/']",
            "profile_link_pattern": r"/faculty-research/directory/[a-z0-9\-]+/?$",
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
        },
        "listing": {
            "card_heading": "a[href*='/faculty-research/directory/'], h3, h2",
            "name": "a[href*='/faculty-research/directory/'], h3, h2",
            "title": "p, span, div, h4",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "skip_research_guess": True,
            "profile_link": "a[href*='/faculty-research/directory/']",
            "profile_link_pattern": r"/faculty-research/directory/[a-z0-9\-]+",
        },
        "profile": {
            "name": "h1",
            "title": "h2, h3, p, [class*='title'], [class*='position']",
            "email": "a[href^='mailto:']",
            "department": "[class*='area'], [class*='department']",
            "research_areas": "[class*='expertise'], [class*='interest'], [class*='research']",
        },
    },
    # Rice Business — /person/{slug} profiles with public emails
    "business.rice.edu": {
        "browser": {
            "mode": "hybrid",
            "directory_wait": "a[href*='/person/']",
            "wait_timeout_ms": 45000,
            "settle_ms": 2000,
            "scroll_to_load": True,
            "wait_min_matches": 5,
            "max_pages": 5,
            "profile_links": "a[href*='/person/']",
            "profile_link_pattern": r"/person/[a-z0-9\-]+/?$",
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
            "goto_timeout_ms": 90000,
            "goto_retries": 3,
        },
        "listing": {
            "card_heading": "a[href*='/person/'], h3, h2",
            "name": "a[href*='/person/'], h3, h2",
            "title": "p, span, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "skip_research_guess": True,
            "profile_link": "a[href*='/person/']",
            "profile_link_pattern": r"/person/[a-z0-9\-]+",
        },
        "profile": {
            "name": "h1",
            "title": "h2, p, [class*='title'], [class*='position']",
            "email": "a[href^='mailto:']",
            "department": "[class*='department'], [class*='field']",
            "research_areas": "[class*='interest'], [class*='expertise'], [class*='research']",
        },
    },
    # MIT Sloan — /faculty/directory/{slug}
    # Profile pages often expose shared assistant mailto: addresses; match emails to names.
    "mitsloan.mit.edu": {
        "browser": {
            "mode": "hybrid",
            "directory_wait": "a[href*='/faculty/directory/']",
            "wait_timeout_ms": 45000,
            "settle_ms": 2000,
            "scroll_to_load": True,
            "wait_min_matches": 5,
            "profile_links": "a[href*='/faculty/directory/']",
            "profile_link_pattern": r"/faculty/directory/[a-z0-9\-]+/?$",
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
            "goto_retries": 2,
        },
        "listing": {
            "card_heading": "a[href*='/faculty/directory/']",
            "name": "a[href*='/faculty/directory/']",
            "title": "p, span, div, li",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "skip_research_guess": True,
            "skip_shared_page_email": True,
            "profile_link": "a[href*='/faculty/directory/']",
            "profile_link_pattern": r"/faculty/directory/[a-z0-9\-]+",
        },
        "profile": {
            "name": "h1",
            "title": "[class*='title'], [class*='position'], [class*='appointment'], h2, p",
            "email": "a[href^='mailto:']",
            "department": "[class*='group'], [class*='area'], [class*='department']",
            "research_areas": "[class*='interest'], [class*='expertise']",
        },
    },
    # Duke Fuqua — /faculty/{slug}
    "www.fuqua.duke.edu": {
        "browser": {
            "mode": "hybrid",
            "directory_wait": "a[href*='/faculty/']",
            "wait_timeout_ms": 30000,
            "settle_ms": 1500,
            "profile_links": "a[href*='/faculty/']",
            "profile_link_pattern": r"/faculty/[a-z0-9\-]+/?$",
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
        },
        "listing": {
            "card_heading": "h4, a[href*='/faculty/']",
            "name": "h4 a, h4, a[href*='/faculty/']",
            "title": "p, span, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "profile_link": "a[href*='/faculty/']",
            "profile_link_pattern": r"/faculty/[a-z0-9\-]+",
        },
        "profile": {
            "name": "h1",
            "title": "h2, h3, h4, p, [class*='title'], [class*='position']",
            "email": "a[href^='mailto:']",
            "department": "[class*='area'], [class*='department']",
            "research_areas": "[class*='interest'], [class*='expertise']",
        },
    },
    # Northwestern Kellogg — new /academics-research/faculty/{slug}/ and legacy .aspx
    "www.kellogg.northwestern.edu": {
        "browser": {
            "mode": "hybrid",
            "directory_wait": (
                "a[href*='/academics-research/faculty/'], "
                "a[href*='/faculty/directory/']"
            ),
            "wait_timeout_ms": 45000,
            "settle_ms": 2000,
            "scroll_to_load": True,
            "wait_min_matches": 5,
            "profile_links": (
                "a[href*='/academics-research/faculty/'], "
                "a[href*='/faculty/directory/']"
            ),
            "profile_link_pattern": (
                r"(?:/academics-research/faculty/[a-z0-9_\-]+/?$|"
                r"/faculty/directory/[a-z0-9_\-]+\.aspx)"
            ),
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
        },
        "listing": {
            "card_heading": "h2, h3, a[href*='/academics-research/faculty/']",
            "name": (
                "h2 a, h3 a, h2, h3, "
                "a[href*='/academics-research/faculty/'], "
                "a[href*='/faculty/directory/']"
            ),
            "title": "p, span, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "profile_link": (
                "a[href*='/academics-research/faculty/'], "
                "a[href*='/faculty/directory/']"
            ),
            "profile_link_pattern": (
                r"(?:/academics-research/faculty/[a-z0-9_\-]+|"
                r"/faculty/directory/[a-z0-9_\-]+\.aspx)"
            ),
        },
        "profile": {
            "name": "h1",
            "title": "p, [class*='title'], [class*='position']",
            "email": "a[href^='mailto:']",
            "department": "[class*='department'], [class*='area']",
            "research_areas": "[class*='interest'], [class*='expertise']",
        },
    },
    # Berkeley Haas — /faculty/{slug}/ only (not bare /faculty/)
    "haas.berkeley.edu": {
        "browser": {
            "mode": "hybrid",
            "directory_wait": "a[href*='/faculty/'], h2, main",
            "wait_timeout_ms": 30000,
            "settle_ms": 1500,
            "scroll_to_load": True,
            "profile_links": "a[href*='/faculty/']",
            "profile_link_pattern": r"/faculty/[a-z0-9\-]+/?$",
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
        },
        "listing": {
            "card_heading": "h2, a[href*='/faculty/']",
            "name": "h2 a, h2, a[href*='/faculty/']",
            "title": "p, span, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "profile_link": "a[href*='/faculty/']",
            "profile_link_pattern": r"/faculty/[a-z0-9\-]+/?$",
        },
        "profile": {
            "name": "h1",
            "title": "p, [class*='title'], [class*='position']",
            "email": "a[href^='mailto:']",
            "department": "[class*='affiliation'], [class*='department']",
            "research_areas": "[class*='interest'], [class*='expertise']",
        },
    },
    # UCLA Anderson — directory slug or area/faculty/slug
    "www.anderson.ucla.edu": {
        "browser": {
            "mode": "profiles",
            "directory_wait": (
                "a[href*='/faculty-and-research/faculty-directory/'], "
                "a[href*='/faculty/']"
            ),
            "wait_timeout_ms": 45000,
            "settle_ms": 2000,
            "scroll_to_load": True,
            "wait_min_matches": 5,
            "profile_links": (
                "a[href*='/faculty-and-research/faculty-directory/'], "
                "a[href*='/faculty-and-research/'][href*='/faculty/']"
            ),
            "profile_link_pattern": (
                r"(?:/faculty-and-research/faculty-directory/[a-z0-9\-]+/?$|"
                r"/faculty-and-research/[a-z0-9\-]+/faculty/[a-z0-9\-]+/?$)"
            ),
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
        },
        "listing": {
            "card_heading": "a[href*='/faculty-and-research/']",
            "name": "a[href*='/faculty-and-research/']",
            "title": "p, span, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "skip_research_guess": True,
            "profile_link": "a[href*='/faculty-and-research/']",
            "profile_link_pattern": (
                r"(?:/faculty-and-research/faculty-directory/[a-z0-9\-]+|"
                r"/faculty-and-research/[a-z0-9\-]+/faculty/[a-z0-9\-]+)"
            ),
        },
        "profile": {
            "name": "h1",
            "title": (
                "[class*='appointment'], [class*='position'], [class*='rank'], "
                "[class*='job-title'], h2"
            ),
            "email": "a[href^='mailto:']",
            "department": "[class*='area'], [class*='department']",
            "research_areas": "[class*='interest'], [class*='expertise']",
        },
    },
    # UNC Kenan-Flagler — /faculty/directory/{slug}/
    "www.kenan-flagler.unc.edu": {
        "browser": {
            "mode": "hybrid",
            "directory_wait": "a[href*='/faculty/directory/'], h3, main",
            "wait_timeout_ms": 30000,
            "settle_ms": 1500,
            "scroll_to_load": True,
            "profile_links": "a[href*='/faculty/directory/']",
            "profile_link_pattern": r"/faculty/directory/[a-z0-9\-]+/?$",
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
        },
        "listing": {
            "card_heading": "h3, a[href*='/faculty/directory/']",
            "name": "h3 a, h3, a[href*='/faculty/directory/']",
            "title": "p, span, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "profile_link": "a[href*='/faculty/directory/']",
            "profile_link_pattern": r"/faculty/directory/[a-z0-9\-]+",
        },
        "profile": {
            "name": "h1",
            "title": "p, [class*='title'], [class*='position']",
            "email": "a[href^='mailto:']",
            "department": "[class*='area'], [class*='department']",
            "research_areas": "[class*='interest'], [class*='expertise']",
        },
    },
    # Michigan Ross — /faculty-research/faculty/{slug}
    "michiganross.umich.edu": {
        "browser": {
            "mode": "hybrid",
            "directory_wait": "a[href*='/faculty-research/faculty/'], main",
            "wait_timeout_ms": 45000,
            "settle_ms": 2000,
            "scroll_to_load": True,
            "wait_min_matches": 5,
            "profile_links": "a[href*='/faculty-research/faculty/']",
            "profile_link_pattern": r"/faculty-research/faculty/[a-z0-9\-]+/?$",
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
        },
        "listing": {
            "card_heading": "h2, h3, a[href*='/faculty-research/faculty/']",
            "name": "h2 a, h3 a, h2, h3, a[href*='/faculty-research/faculty/']",
            "title": "p, span, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "profile_link": "a[href*='/faculty-research/faculty/']",
            "profile_link_pattern": r"/faculty-research/faculty/[a-z0-9\-]+",
        },
        "profile": {
            "name": "h1",
            "title": "p, [class*='title'], [class*='position']",
            "email": "a[href^='mailto:']",
            "department": "[class*='area'], [class*='department']",
            "research_areas": "[class*='interest'], [class*='expertise']",
        },
    },
    # Yale SOM — optional; JS-heavy directory
    "som.yale.edu": {
        "browser": {
            "mode": "profiles",
            "directory_wait": "a[href*='/faculty/'], a[href*='/faculty-research/']",
            "wait_timeout_ms": 60000,
            "settle_ms": 3000,
            "scroll_to_load": True,
            "wait_min_matches": 3,
            "profile_links": "a[href*='/faculty/']",
            "profile_link_pattern": r"/faculty/[a-z0-9\-]+/?$",
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
        },
        "listing": {
            "card_heading": "h2, h3, a[href*='/faculty/']",
            "name": "h2 a, h3 a, a[href*='/faculty/']",
            "title": "p, span, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "skip_research_guess": True,
            "profile_link": "a[href*='/faculty/']",
            "profile_link_pattern": r"/faculty/[a-z0-9\-]+",
        },
        "profile": {
            "name": "h1",
            "title": "p, [class*='title']",
            "email": "a[href^='mailto:']",
            "department": "[class*='area'], [class*='department']",
            "research_areas": "[class*='interest'], [class*='expertise']",
        },
    },
    # Columbia CBS — person pages only under /faculty/people/{slug}
    "business.columbia.edu": {
        "browser": {
            "mode": "profiles",
            "directory_wait": "a[href*='/faculty/people/'], main",
            "wait_timeout_ms": 60000,
            "settle_ms": 3000,
            "scroll_to_load": True,
            "wait_min_matches": 3,
            "profile_links": "a[href*='/faculty/people/']",
            "profile_link_pattern": r"/faculty/people/[a-z0-9\-]+/?$",
            "require_person_link_text": True,
            "profile_wait": "h1, a[href^='mailto:']",
        },
        "listing": {
            "card_heading": "h2, h3, a[href*='/faculty/people/']",
            "name": "h2 a, h3 a, a[href*='/faculty/people/']",
            "title": "p, span, div",
            "email": "a[href^='mailto:']",
            "department": "",
            "research_areas": "",
            "skip_research_guess": True,
            "profile_link": "a[href*='/faculty/people/']",
            "profile_link_pattern": r"/faculty/people/[a-z0-9\-]+",
        },
        "profile": {
            "name": "h1",
            "title": "p, [class*='title']",
            "email": "a[href^='mailto:']",
            "department": "[class*='area'], [class*='department']",
            "research_areas": "[class*='interest'], [class*='expertise']",
        },
    },
}

# Aliases for redirects / missing www
DOMAIN_ALIASES: dict[str, str] = {
    "herbert.miami.edu": "www.herbert.miami.edu",
    "miamiherbert.miami.edu": "www.herbert.miami.edu",
    "stern.nyu.edu": "www.stern.nyu.edu",
    "mccombs.utexas.edu": "www.mccombs.utexas.edu",
    "hbs.edu": "www.hbs.edu",
    "darden.virginia.edu": "www.darden.virginia.edu",
    "www.business.rice.edu": "business.rice.edu",
    "fuqua.duke.edu": "www.fuqua.duke.edu",
    "kellogg.northwestern.edu": "www.kellogg.northwestern.edu",
    "anderson.ucla.edu": "www.anderson.ucla.edu",
    "kenan-flagler.unc.edu": "www.kenan-flagler.unc.edu",
    "www.haas.berkeley.edu": "haas.berkeley.edu",
    "www.michiganross.umich.edu": "michiganross.umich.edu",
    "www.mitsloan.mit.edu": "mitsloan.mit.edu",
    "www.som.yale.edu": "som.yale.edu",
    "www.business.columbia.edu": "business.columbia.edu",
}


def resolve_domain_override(netloc: str) -> dict:
    """Look up DOMAIN_OVERRIDES with www-stripping and alias support."""
    host = (netloc or "").strip().lower()
    if not host:
        return {}
    if host in DOMAIN_OVERRIDES:
        return DOMAIN_OVERRIDES[host]
    if host in DOMAIN_ALIASES:
        return DOMAIN_OVERRIDES.get(DOMAIN_ALIASES[host], {})
    if host.startswith("www.") and host[4:] in DOMAIN_OVERRIDES:
        return DOMAIN_OVERRIDES[host[4:]]
    bare = f"www.{host}"
    if bare in DOMAIN_OVERRIDES:
        return DOMAIN_OVERRIDES[bare]
    return {}
