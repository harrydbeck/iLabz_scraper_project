"""Generic faculty and editorial-board page parser with domain overrides."""

from __future__ import annotations

import logging
import re
import time
from dataclasses import replace
from datetime import date
from typing import Callable
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from models import FacultyRecord, USER_AGENT, find_emails, is_valid_email
from parsers.domain_overrides import resolve_domain_override
from parsers.html_utils import (
    choose_source_department,
    extract_listing_records,
    guess_department,
    guess_research_areas,
    is_plausible_person_name,
    looks_like_department,
    refresh_record_quality,
    _normalize_department,
    _normalize_research_areas,
)

logger = logging.getLogger(__name__)

FACULTY_CLASS_HINTS = ("faculty", "staff", "person", "profile", "member", "directory")
NAME_CLASS_HINTS = ("name", "fullname", "person-name")
TITLE_CLASS_HINTS = ("title", "rank", "position", "role", "job-title")
EMAIL_CLASS_HINTS = ("email", "e-mail", "mail")
RESEARCH_CLASS_HINTS = ("research", "interest", "expertise", "specialty", "bio")
EDITORIAL_CLASS_HINTS = ("editor", "editorial", "board", "associate")
MAILTO_HREF_RE = re.compile(r"^mailto:", re.I)


class GenericParser:
    def __init__(
        self,
        delay_sec: float = 2.5,
        session: requests.Session | None = None,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> None:
        self.delay_sec = delay_sec
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})
        self.sleep_fn = sleep_fn or time.sleep
        self._robots_cache: dict[str, RobotFileParser] = {}

    def parse_source(
        self,
        url: str,
        source_type: str,
        institution: str,
        department: str = "",
        notes: str = "",
    ) -> list[FacultyRecord]:
        pages = self._collect_listing_pages(url)
        records: list[FacultyRecord] = []
        seen_profile_urls: set[str] = set()

        for page_url, soup in pages:
            page_records = self._parse_listing_page(
                soup=soup,
                page_url=page_url,
                source_type=source_type,
                institution=institution,
                department=department,
                notes=notes,
            )
            for record in page_records:
                records.append(record)
                profile_url = record.notes.split("profile_url=")[-1] if "profile_url=" in record.notes else ""
                if profile_url and profile_url not in seen_profile_urls:
                    seen_profile_urls.add(profile_url)
                    enriched = self._enrich_from_profile(record, profile_url)
                    records[-1] = enriched

        return records

    def _collect_listing_pages(self, start_url: str) -> list[tuple[str, BeautifulSoup]]:
        pages: list[tuple[str, BeautifulSoup]] = []
        visited: set[str] = set()
        next_url: str | None = start_url

        while next_url and next_url not in visited:
            visited.add(next_url)
            if not self._can_fetch(next_url):
                logger.warning("Blocked by robots.txt: %s", next_url)
                break

            response = self._fetch(next_url)
            if response is None:
                break

            soup = BeautifulSoup(response.text, "lxml")
            pages.append((next_url, soup))
            next_url = self._find_next_page_url(next_url, soup)

        return pages

    def _parse_listing_page(
        self,
        soup: BeautifulSoup,
        page_url: str,
        source_type: str,
        institution: str,
        department: str,
        notes: str,
    ) -> list[FacultyRecord]:
        domain = urlparse(page_url).netloc
        override = resolve_domain_override(domain)
        listing_cfg = override.get("listing", {})

        if listing_cfg.get("container"):
            records = extract_listing_records(
                soup,
                page_url,
                listing_cfg,
                source_type=source_type,
                institution=institution,
                department=department,
                notes=notes,
                date_collected=date.today().isoformat(),
            )
            return [r for r in records if is_plausible_person_name(r.name)]

        containers = self._find_containers(soup, listing_cfg.get("container"), source_type)
        if not containers:
            return []

        records: list[FacultyRecord] = []
        for container in containers:
            record = self._extract_record_from_container(
                container=container,
                listing_cfg=listing_cfg,
                page_url=page_url,
                source_type=source_type,
                institution=institution,
                department=department,
                notes=notes,
            )
            if is_plausible_person_name(record.name):
                records.append(record)
        return records

    def _find_containers(self, soup: BeautifulSoup, selector: str | None, source_type: str) -> list:
        if selector:
            return soup.select(selector)

        if source_type == "editorial_board":
            editorial_nodes = []
            for tag in soup.find_all(["li", "tr", "p", "div"]):
                text = self._extract_text(tag)
                if not text:
                    continue
                lower_text = text.lower()
                classes = " ".join(tag.get("class", [])).lower()
                blob = f"{lower_text} {classes}"
                if any(hint in blob for hint in EDITORIAL_CLASS_HINTS) or (
                    len(text.split()) <= 8 and tag.find("a", href=MAILTO_HREF_RE)
                ):
                    editorial_nodes.append(tag)
            if editorial_nodes:
                return editorial_nodes

        containers: list = []
        for tag in soup.find_all(True):
            classes = " ".join(tag.get("class", [])).lower()
            tag_id = (tag.get("id") or "").lower()
            blob = f"{classes} {tag_id}"
            if any(hint in blob for hint in FACULTY_CLASS_HINTS):
                if tag.find(["h1", "h2", "h3", "h4", "a"]) or tag.find("a", href=MAILTO_HREF_RE):
                    containers.append(tag)

        if containers:
            return self._dedupe_elements(containers)

        return soup.find_all(["article", "li", "tr"])

    def _extract_record_from_container(
        self,
        container,
        listing_cfg: dict,
        page_url: str,
        source_type: str,
        institution: str,
        department: str,
        notes: str,
    ) -> FacultyRecord:
        name = self._select_text(container, listing_cfg.get("name")) or self._guess_name(container)
        title = self._select_text(container, listing_cfg.get("title")) or self._guess_title(container)
        email = self._select_email(container, listing_cfg.get("email")) or self._guess_email(container)
        source_dept = choose_source_department(department)
        page_department = self._select_text(container, listing_cfg.get("department")) or ""
        if page_department and not looks_like_department(page_department):
            page_department = ""
        if not page_department:
            page_department = guess_department(container)
        research_areas = (
            self._select_text(container, listing_cfg.get("research_areas"))
            or guess_research_areas(container, name=name, title=title)
        )
        dept = _normalize_department(page_department or source_dept, name=name, title=title)
        research_areas = _normalize_research_areas(
            research_areas, name=name, title=title, department=dept
        )
        profile_url = self._select_href(
            container, listing_cfg.get("profile_link"), page_url
        ) or self._guess_profile_url(container, page_url)

        confidence = "high" if name and (email or title) else "medium"
        if not name or (not email and not title):
            confidence = "low"

        review_flags: list[str] = []
        if not is_valid_email(email):
            review_flags.append("invalid_email" if email else "missing_email")
        if confidence == "low":
            review_flags.append("low_confidence_parse")

        extra_notes = notes
        if profile_url:
            profile_note = f"profile_url={profile_url}"
            extra_notes = f"{notes}; {profile_note}".strip("; ")

        return FacultyRecord(
            name=name,
            title=title,
            institution=institution,
            department=dept,
            email=email,
            research_areas=research_areas,
            source_url=page_url,
            source_type=source_type,
            date_collected=date.today().isoformat(),
            notes=extra_notes,
            confidence=confidence,
            review_reason="; ".join(review_flags),
        )

    def _enrich_from_profile(self, record: FacultyRecord, profile_url: str) -> FacultyRecord:
        if not self._can_fetch(profile_url):
            return record

        response = self._fetch(profile_url)
        if response is None:
            return record

        domain = urlparse(profile_url).netloc
        profile_cfg = resolve_domain_override(domain).get("profile", {})
        soup = BeautifulSoup(response.text, "lxml")

        email = record.email or self._select_email(soup, profile_cfg.get("email")) or self._guess_email(soup)
        title = record.title or self._select_text(soup, profile_cfg.get("title"))
        page_department = (
            self._select_text(soup, profile_cfg.get("department"))
            or guess_department(soup, fallback=record.department)
        )
        research_areas = (
            record.research_areas
            or self._select_text(soup, profile_cfg.get("research_areas"))
            or guess_research_areas(soup, name=record.name, title=title or record.title)
        )
        dept = _normalize_department(
            page_department or choose_source_department(record.department),
            name=record.name,
            title=title or record.title,
        )
        research_areas = _normalize_research_areas(
            research_areas, name=record.name, title=title or record.title, department=dept
        )

        clean_notes = re.sub(r";?\s*profile_url=[^;]+", "", record.notes).strip("; ").strip()
        updated = replace(
            record,
            email=email,
            title=title or record.title,
            department=dept or record.department,
            research_areas=research_areas,
            notes=clean_notes,
        )
        return refresh_record_quality(updated)

    def _find_next_page_url(self, current_url: str, soup: BeautifulSoup) -> str | None:
        domain = urlparse(current_url).netloc
        pagination_cfg = resolve_domain_override(domain).get("pagination", {})
        next_selector = pagination_cfg.get("next")

        candidates: list[str] = []
        if next_selector:
            for link in soup.select(next_selector):
                href = link.get("href")
                if href:
                    candidates.append(urljoin(current_url, href))
        else:
            for link in soup.find_all("a", href=True):
                text = self._extract_text(link).lower()
                rel = " ".join(link.get("rel", [])).lower()
                if rel == "next" or text in {"next", "next page", ">", "»"}:
                    candidates.append(urljoin(current_url, link["href"]))

        for candidate in candidates:
            if candidate != current_url:
                return candidate
        return None

    def _fetch(self, url: str) -> requests.Response | None:
        try:
            self.sleep_fn(self.delay_sec)
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            logger.error("Request failed for %s: %s", url, exc)
            return None

    def _can_fetch(self, url: str) -> bool:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return False

        base = f"{parsed.scheme}://{parsed.netloc}"
        if base not in self._robots_cache:
            parser = RobotFileParser()
            robots_url = urljoin(base, "/robots.txt")
            parser.set_url(robots_url)
            try:
                parser.read()
            except Exception:
                logger.warning("Could not read robots.txt for %s; allowing fetch", base)
                self._robots_cache[base] = parser
                return True
            self._robots_cache[base] = parser

        return self._robots_cache[base].can_fetch(USER_AGENT, url)

    def _select_text(self, root, selector: str | None) -> str:
        if not selector:
            return ""
        node = root.select_one(selector)
        return self._extract_text(node) if node else ""

    def _select_email(self, root, selector: str | None) -> str:
        if selector:
            node = root.select_one(selector)
            if node:
                href = node.get("href", "")
                if href.lower().startswith("mailto:"):
                    return href.split(":", 1)[1].split("?")[0].strip()
                text = self._extract_text(node)
                matches = find_emails(text)
                return matches[0] if matches else text
        return ""

    def _select_href(self, root, selector: str | None, page_url: str = "") -> str:
        if not selector:
            return ""
        node = root.select_one(selector)
        if node and node.get("href"):
            return urljoin(page_url, node["href"]) if page_url else node["href"]
        return ""

    def _guess_name(self, container) -> str:
        for selector in ["h1", "h2", "h3", "h4", "strong", "a"]:
            for node in container.select(selector):
                text = self._extract_text(node)
                if is_plausible_person_name(text):
                    classes = " ".join(node.get("class", [])).lower()
                    if any(hint in classes for hint in NAME_CLASS_HINTS) or selector in {"h1", "h2", "h3", "h4"}:
                        return text
        return ""

    def _guess_title(self, container) -> str:
        for node in container.find_all(["span", "p", "div", "em", "small"]):
            classes = " ".join(node.get("class", [])).lower()
            if any(hint in classes for hint in TITLE_CLASS_HINTS):
                text = self._extract_text(node)
                if text and text != self._guess_name(container):
                    return text
        return ""

    def _guess_email(self, container) -> str:
        for link in container.find_all("a", href=True):
            if link["href"].lower().startswith("mailto:"):
                return link["href"].split(":", 1)[1].split("?")[0].strip()
        text = container.get_text(" ", strip=True)
        matches = find_emails(text)
        return matches[0] if matches else ""

    def _guess_research_areas(self, container) -> str:
        return guess_research_areas(container)

    def _guess_profile_url(self, container, page_url: str) -> str:
        for link in container.find_all("a", href=True):
            href = link["href"]
            if href.lower().startswith("mailto:"):
                continue
            text = self._extract_text(link)
            classes = " ".join(link.get("class", [])).lower()
            if text and (any(hint in classes for hint in NAME_CLASS_HINTS) or len(text.split()) <= 4):
                return urljoin(page_url, href)
        return ""

    def _dedupe_elements(self, elements: list) -> list:
        seen: set[int] = set()
        unique = []
        for element in elements:
            element_id = id(element)
            if element_id in seen:
                continue
            if any(element in other.descendants for other in unique):
                continue
            seen.add(element_id)
            unique.append(element)
        return unique

    @staticmethod
    def _extract_text(node) -> str:
        if node is None:
            return ""
        return re.sub(r"\s+", " ", node.get_text(" ", strip=True))
