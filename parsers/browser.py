"""Browser-based faculty directory crawler using Playwright."""

from __future__ import annotations

import logging
import os
import platform
import time
from datetime import date
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from models import FacultyRecord, USER_AGENT, is_valid_email
from parsers.domain_overrides import resolve_domain_override
from parsers.html_utils import (
    collect_profile_links,
    collect_sub_listing_links,
    email_likely_belongs_to_name,
    extract_listing_records,
    extract_profile_record,
    find_next_page_url,
    is_plausible_person_name,
    refresh_record_quality,
)

logger = logging.getLogger(__name__)


def _resolve_chromium_executable() -> str | None:
    """
    Prefer an explicit env path, then same-architecture Playwright Chromium builds.
    Never fall back to opposite-arch binaries (SEGV on Apple Silicon).
    """
    env_path = (os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH") or "").strip()
    if env_path and Path(env_path).exists():
        return env_path

    cache = Path.home() / "Library/Caches/ms-playwright"
    machine = platform.machine().lower()
    prefer_arm = machine in {"arm64", "aarch64"}

    if prefer_arm:
        patterns = (
            "chromium-*/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
            "chromium_headless_shell-*/chrome-headless-shell-mac-arm64/chrome-headless-shell",
        )
    else:
        patterns = (
            "chromium-*/chrome-mac-x64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
            "chromium_headless_shell-*/chrome-headless-shell-mac-x64/chrome-headless-shell",
        )

    candidates: list[Path] = []
    for pattern in patterns:
        candidates.extend(sorted(cache.glob(pattern), reverse=True))

    seen: set[str] = set()
    for path in candidates:
        # Resolve symlinks but skip if the resolved path is the wrong arch folder name
        resolved = path.resolve() if path.exists() else path
        key = str(resolved)
        if key in seen:
            continue
        seen.add(key)
        if not resolved.exists():
            continue
        path_str = str(resolved)
        if prefer_arm and "mac-x64" in path_str and "arm64" not in path_str:
            continue
        if not prefer_arm and "mac-arm64" in path_str:
            continue
        return key
    return None


def dedupe_listing_records(records: list[FacultyRecord]) -> list[FacultyRecord]:
    """
    Drop records that are the literal same listing card seen twice (e.g.
    from overlapping pagination). Two different people who happen to share
    a name are NOT the same person just because neither has an email yet
    (email is usually still blank at this pre-enrichment stage) — name
    alone isn't a safe identity key, so a blank-email match also requires
    title+department to agree before it's treated as a duplicate.
    """
    unique: list[FacultyRecord] = []
    seen: set[tuple[str, str, str, str]] = set()
    for record in records:
        name_key = (record.name or "").lower()
        email_key = (record.email or "").lower()
        if email_key:
            key = (name_key, email_key, "", "")
        else:
            key = (name_key, "", (record.title or "").lower(), (record.department or "").lower())
        if key in seen:
            continue
        seen.add(key)
        unique.append(record)
    return unique


class BrowserParser:
    """
    Crawl a faculty directory in a real browser.

    Modes (set via domain_overrides['browser']['mode']):
      - listing: extract professors from directory page cards (fast)
      - profiles: find profile links and visit each profile (default)
      - hybrid: listing first, then visit profile URLs for missing email/research
    """

    def __init__(
        self,
        delay_sec: float = 2.5,
        headed: bool = False,
        max_profiles: int | None = None,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> None:
        self.delay_sec = delay_sec
        self.headed = headed
        self.max_profiles = max_profiles
        self.sleep_fn = sleep_fn or time.sleep
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None

    def start(self) -> None:
        """Launch a shared Playwright browser/context for the whole scrape run."""
        if self._context is not None:
            return
        if (os.environ.get("CURSOR_SANDBOX") or "").strip().lower() == "seatbelt":
            raise RuntimeError(
                "Playwright Chromium cannot run under Cursor seatbelt sandbox "
                "(SIGABRT/EPERM). Run ./run_loop_smoke.sh or ./run_full_scrape.sh "
                "from Terminal.app instead."
            )
        self._playwright = sync_playwright().start()
        launch_kwargs: dict = {"headless": not self.headed}
        executable = _resolve_chromium_executable()
        if executable:
            launch_kwargs["executable_path"] = executable
            logger.info("Launching Chromium from %s", executable)
        try:
            self._browser = self._playwright.chromium.launch(**launch_kwargs)
        except Exception as first_err:
            err_text = str(first_err)
            seatbelt_like = (
                "SIGABRT" in err_text
                or "EPERM" in err_text
                or "Target page, context or browser has been closed" in err_text
            )
            if seatbelt_like and (os.environ.get("CURSOR_SANDBOX") or "").strip():
                self.close()
                raise RuntimeError(
                    "Playwright Chromium launch aborted (likely Cursor sandbox). "
                    "Run ./run_full_scrape.sh from Terminal.app instead."
                ) from first_err
            logger.warning(
                "Default Chromium launch failed (%s); trying channel=chrome",
                first_err,
            )
            try:
                self._browser = self._playwright.chromium.launch(
                    headless=not self.headed,
                    channel="chrome",
                )
            except Exception:
                # Clean up half-started Playwright so callers can continue safely
                self.close()
                raise
        assert self._browser is not None
        self._context = self._browser.new_context(user_agent=USER_AGENT)

    def close(self) -> None:
        """Shut down the shared browser session."""
        try:
            if self._context is not None:
                self._context.close()
        finally:
            self._context = None
            try:
                if self._browser is not None:
                    self._browser.close()
            finally:
                self._browser = None
                if self._playwright is not None:
                    self._playwright.stop()
                    self._playwright = None

    def __enter__(self) -> "BrowserParser":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def parse_source(
        self,
        url: str,
        source_type: str,
        institution: str,
        department: str = "",
        notes: str = "",
    ) -> list[FacultyRecord]:
        domain = urlparse(url).netloc
        override = resolve_domain_override(domain)
        browser_cfg = override.get("browser", {})
        listing_cfg = override.get("listing", {})
        mode = (browser_cfg.get("mode") or "profiles").lower()

        owned_session = self._context is None
        if owned_session:
            self.start()
        assert self._context is not None
        page = self._context.new_page()
        try:
            return self._parse_with_page(
                page=page,
                url=url,
                source_type=source_type,
                institution=institution,
                department=department,
                notes=notes,
                override=override,
                browser_cfg=browser_cfg,
                listing_cfg=listing_cfg,
                mode=mode,
            )
        finally:
            page.close()
            if owned_session:
                self.close()

    def _parse_with_page(
        self,
        page: Page,
        url: str,
        source_type: str,
        institution: str,
        department: str,
        notes: str,
        override: dict,
        browser_cfg: dict,
        listing_cfg: dict,
        mode: str,
    ) -> list[FacultyRecord]:
        can_list = bool(listing_cfg.get("container") or listing_cfg.get("card_heading"))
        if mode in {"listing", "hybrid"} and can_list:
            records = self._parse_listing_pages(
                page=page,
                start_url=url,
                source_type=source_type,
                institution=institution,
                department=department,
                notes=notes,
                browser_cfg=browser_cfg,
                listing_cfg=listing_cfg,
                pagination_cfg=override.get("pagination", {}),
            )
            logger.info("Listing mode collected %s records from %s", len(records), url)
            if not records:
                self._log_directory_diagnostics(page, url, browser_cfg)

            if mode == "hybrid":
                records = self._enrich_from_profiles(
                    page=page,
                    records=records,
                    source_url=url,
                    source_type=source_type,
                    institution=institution,
                    department=department,
                    notes=notes,
                    profile_cfg=override.get("profile", {}),
                    browser_cfg=browser_cfg,
                )
            return [r for r in records if is_plausible_person_name(r.name)]

        profile_urls = self._collect_directory_profile_urls(
            page, url, browser_cfg, override.get("pagination", {})
        )
        logger.info("Found %s profile links on directory %s", len(profile_urls), url)
        if not profile_urls:
            self._log_directory_diagnostics(page, url, browser_cfg)

        if self.max_profiles is not None:
            profile_urls = profile_urls[: self.max_profiles]
            logger.info("Limiting to first %s profiles (--max-profiles)", len(profile_urls))

        records: list[FacultyRecord] = []
        for index, profile_url in enumerate(profile_urls, start=1):
            logger.info("Profile %s/%s: %s", index, len(profile_urls), profile_url)
            try:
                record = self._parse_profile_page(
                    page=page,
                    profile_url=profile_url,
                    source_url=url,
                    source_type=source_type,
                    institution=institution,
                    department=department,
                    notes=notes,
                    profile_cfg=override.get("profile", {}),
                    browser_cfg=browser_cfg,
                )
            except Exception as exc:
                # Keep partial results when a single profile times out / network-glitches
                logger.warning(
                    "Skipping profile %s after error (%s): %s",
                    profile_url,
                    type(exc).__name__,
                    exc,
                )
                continue
            if is_plausible_person_name(record.name):
                records.append(record)
            else:
                logger.warning("Skipping non-person name %r from %s", record.name, profile_url)
        return records

    def _parse_listing_pages(
        self,
        page: Page,
        start_url: str,
        source_type: str,
        institution: str,
        department: str,
        notes: str,
        browser_cfg: dict,
        listing_cfg: dict,
        pagination_cfg: dict,
    ) -> list[FacultyRecord]:
        all_records: list[FacultyRecord] = []
        seen_pages: set[str] = set()
        next_url: str | None = start_url
        pages_seen = 0
        max_pages = int(browser_cfg.get("max_pages") or 50)

        while next_url and next_url not in seen_pages and pages_seen < max_pages:
            seen_pages.add(next_url)
            pages_seen += 1
            html = self._goto(
                page,
                next_url,
                browser_cfg.get("directory_wait"),
                wait_timeout_ms=browser_cfg.get("wait_timeout_ms"),
                settle_ms=browser_cfg.get("settle_ms"),
                scroll_to_load=bool(browser_cfg.get("scroll_to_load")),
                wait_min_matches=int(browser_cfg.get("wait_min_matches") or 0),
                click_before_wait=list(browser_cfg.get("click_before_wait") or []),
                **self._nav_kwargs(browser_cfg),
            )
            soup = BeautifulSoup(html, "lxml")
            page_records = extract_listing_records(
                soup,
                next_url,
                listing_cfg,
                source_type=source_type,
                institution=institution,
                department=department,
                notes=notes,
                date_collected=date.today().isoformat(),
            )
            logger.info("Page %s: extracted %s faculty cards", next_url, len(page_records))
            all_records.extend(page_records)
            next_url = find_next_page_url(soup, next_url, pagination_cfg)

        if self.max_profiles is not None:
            all_records = all_records[: self.max_profiles]
            logger.info("Limiting to first %s listing records (--max-profiles)", len(all_records))

        return dedupe_listing_records(all_records)

    def _enrich_from_profiles(
        self,
        page: Page,
        records: list[FacultyRecord],
        source_url: str,
        source_type: str,
        institution: str,
        department: str,
        notes: str,
        profile_cfg: dict,
        browser_cfg: dict,
    ) -> list[FacultyRecord]:
        """Visit profile pages when email or research areas are missing."""
        enrich_department = bool(browser_cfg.get("enrich_department", False))
        enriched: list[FacultyRecord] = []
        for index, record in enumerate(records, start=1):
            needs_email = not is_valid_email(record.email)
            needs_research = not (record.research_areas or "").strip()
            needs_department = not (record.department or "").strip()
            should_visit = needs_email or needs_research or (enrich_department and needs_department)
            if not should_visit:
                enriched.append(record)
                continue

            profile_url = ""
            if "profile_url=" in record.notes:
                profile_url = record.notes.split("profile_url=")[-1].split(";")[0].strip()
            if not profile_url:
                enriched.append(record)
                continue

            logger.info(
                "Enriching profile %s/%s (email=%s research=%s dept=%s): %s",
                index,
                len(records),
                needs_email,
                needs_research,
                needs_department and enrich_department,
                profile_url,
            )
            try:
                profile = self._parse_profile_page(
                    page=page,
                    profile_url=profile_url,
                    source_url=source_url,
                    source_type=source_type,
                    institution=institution,
                    department=department or record.department,
                    notes=notes,
                    profile_cfg=profile_cfg,
                    browser_cfg=browser_cfg,
                )
            except Exception as exc:
                logger.warning(
                    "Enrichment skipped for %s (%s): %s",
                    profile_url,
                    type(exc).__name__,
                    exc,
                )
                enriched.append(record)
                continue
            if needs_email and is_valid_email(profile.email):
                if not record.name or email_likely_belongs_to_name(profile.email, record.name):
                    record.email = profile.email
                elif email_likely_belongs_to_name(profile.email, profile.name or ""):
                    record.email = profile.email
            if not record.title and profile.title:
                record.title = profile.title
            if needs_department and profile.department:
                record.department = profile.department
            if needs_research and profile.research_areas:
                record.research_areas = profile.research_areas
            # Prefer a real person name over section-heading chrome from listing pages
            if profile.name and is_plausible_person_name(profile.name):
                if not record.name or not is_plausible_person_name(record.name):
                    record.name = profile.name
            enriched.append(refresh_record_quality(record))
        return enriched

    def _collect_directory_profile_urls(
        self,
        page: Page,
        start_url: str,
        browser_cfg: dict,
        pagination_cfg: dict,
    ) -> list[str]:
        all_links: list[str] = []
        seen_pages: set[str] = set()
        next_url: str | None = start_url
        follow_sub_listings = bool(browser_cfg.get("follow_sub_listings", False))
        pages_seen = 0
        max_pages = int(browser_cfg.get("max_pages") or 50)
        # Stop paging once we have enough unique links for this run
        link_budget = self.max_profiles if self.max_profiles is not None else None

        while next_url and next_url not in seen_pages and pages_seen < max_pages:
            seen_pages.add(next_url)
            pages_seen += 1
            logger.info("Directory page %s/%s: %s", pages_seen, max_pages, next_url)
            try:
                html = self._goto(
                    page,
                    next_url,
                    browser_cfg.get("directory_wait"),
                    wait_timeout_ms=browser_cfg.get("wait_timeout_ms"),
                    settle_ms=browser_cfg.get("settle_ms"),
                    scroll_to_load=bool(browser_cfg.get("scroll_to_load")),
                    wait_min_matches=int(browser_cfg.get("wait_min_matches") or 0),
                    click_before_wait=list(browser_cfg.get("click_before_wait") or []),
                    **self._nav_kwargs(browser_cfg),
                )
            except Exception as exc:
                logger.warning(
                    "Directory page failed (%s) %s: %s",
                    type(exc).__name__,
                    next_url,
                    exc,
                )
                # Keep whatever links we already have instead of failing the
                # whole school over one bad page later in pagination; but if
                # even the first page fails, there's nothing to salvage.
                if all_links:
                    break
                raise
            soup = BeautifulSoup(html, "lxml")
            page_links = collect_profile_links(soup, next_url, browser_cfg)
            all_links.extend(page_links)
            logger.info(
                "Directory page yielded %s profile links (%s unique so far)",
                len(page_links),
                len({u.split("#", 1)[0].rstrip("/") for u in all_links}),
            )

            if follow_sub_listings and len(page_links) < 5:
                sub_listings = collect_sub_listing_links(soup, next_url, browser_cfg)
                max_sub_listings = browser_cfg.get("max_sub_listings", 25)
                for sub_url in sub_listings[:max_sub_listings]:
                    if sub_url in seen_pages:
                        continue
                    seen_pages.add(sub_url)
                    logger.info("Following sub-listing: %s", sub_url)
                    try:
                        sub_html = self._goto(
                            page,
                            sub_url,
                            browser_cfg.get("directory_wait"),
                            wait_timeout_ms=browser_cfg.get("wait_timeout_ms"),
                            settle_ms=browser_cfg.get("settle_ms"),
                            **self._nav_kwargs(browser_cfg),
                        )
                    except Exception as exc:
                        logger.warning(
                            "Sub-listing failed %s (%s): %s",
                            sub_url,
                            type(exc).__name__,
                            exc,
                        )
                        continue
                    sub_soup = BeautifulSoup(sub_html, "lxml")
                    all_links.extend(collect_profile_links(sub_soup, sub_url, browser_cfg))

            unique_so_far = len({u.split("#", 1)[0].rstrip("/") for u in all_links})
            if link_budget is not None and unique_so_far >= link_budget:
                logger.info(
                    "Stopping directory pagination early — have %s links (budget %s)",
                    unique_so_far,
                    link_budget,
                )
                break

            next_url = find_next_page_url(soup, next_url, pagination_cfg)

        seen: set[str] = set()
        unique: list[str] = []
        for link in all_links:
            normalized = link.split("#", 1)[0].rstrip("/")
            if normalized not in seen:
                seen.add(normalized)
                unique.append(link)
        return unique

    def _parse_profile_page(
        self,
        page: Page,
        profile_url: str,
        source_url: str,
        source_type: str,
        institution: str,
        department: str,
        notes: str,
        profile_cfg: dict,
        browser_cfg: dict,
    ) -> FacultyRecord:
        html = self._goto(
            page,
            profile_url,
            browser_cfg.get("profile_wait"),
            wait_timeout_ms=(
                browser_cfg.get("profile_wait_timeout_ms")
                if browser_cfg.get("profile_wait_timeout_ms") is not None
                else browser_cfg.get("wait_timeout_ms")
            ),
            settle_ms=browser_cfg.get("profile_settle_ms"),
            **self._nav_kwargs(browser_cfg),
        )
        soup = BeautifulSoup(html, "lxml")
        row = extract_profile_record(
            soup,
            profile_url,
            profile_cfg,
            source_url=source_url,
            source_type=source_type,
            institution=institution,
            department=department,
            notes=notes,
            date_collected=date.today().isoformat(),
        )
        return FacultyRecord.from_row(row)

    @staticmethod
    def _nav_kwargs(browser_cfg: dict) -> dict:
        """Optional navigation resilience knobs from domain overrides."""
        kwargs: dict = {}
        if browser_cfg.get("goto_timeout_ms") is not None:
            kwargs["goto_timeout_ms"] = int(browser_cfg["goto_timeout_ms"])
        if browser_cfg.get("goto_retries") is not None:
            kwargs["goto_retries"] = int(browser_cfg["goto_retries"])
        return kwargs

    def _goto(
        self,
        page: Page,
        url: str,
        wait_selector: str | None = None,
        *,
        wait_timeout_ms: int | None = None,
        settle_ms: int | None = None,
        scroll_to_load: bool = False,
        wait_min_matches: int = 0,
        click_before_wait: list[str] | None = None,
        goto_timeout_ms: int | None = None,
        goto_retries: int | None = None,
    ) -> str:
        self.sleep_fn(self.delay_sec)
        nav_timeout = int(goto_timeout_ms or 60000)
        retries = max(1, int(goto_retries or 1))
        last_err: Exception | None = None
        for attempt in range(1, retries + 1):
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=nav_timeout)
                last_err = None
                break
            except Exception as exc:
                last_err = exc
                msg = str(exc)
                retryable = any(
                    token in msg
                    for token in (
                        "Timeout",
                        "ERR_NETWORK_IO_SUSPENDED",
                        "ERR_CONNECTION",
                        "ERR_ABORTED",
                        "net::ERR_",
                        "Navigation interrupted",
                    )
                )
                if attempt >= retries or not retryable:
                    raise
                logger.warning(
                    "Navigation retry %s/%s for %s (%s)",
                    attempt,
                    retries,
                    url,
                    type(exc).__name__,
                )
                self.sleep_fn(min(2.0 * attempt, 6.0))
        # Every loop exit path above either breaks after success (last_err
        # reset to None) or raises directly — so reaching here always means
        # last_err is None. (Previously had a dead `if last_err: raise` here.)

        timeout = wait_timeout_ms if wait_timeout_ms is not None else 15000

        # Optional UI clicks (e.g. MSU "Faculty" employment filter)
        for click_sel in click_before_wait or []:
            try:
                locator = page.locator(click_sel).first
                if locator.count() > 0:
                    locator.click(timeout=3000)
                    self.sleep_fn(0.8)
            except Exception:
                logger.debug("click_before_wait missed %s on %s", click_sel, url)

        selector_ok = False
        if wait_selector:
            try:
                page.wait_for_selector(wait_selector, timeout=timeout)
                selector_ok = True
            except Exception:
                logger.warning("Timed out waiting for selector %s on %s", wait_selector, url)
        else:
            try:
                page.wait_for_load_state("networkidle", timeout=timeout)
                selector_ok = True
            except Exception:
                logger.debug("networkidle wait timed out on %s (no wait_selector configured)", url)

        if scroll_to_load:
            self._scroll_page(page)

        if wait_selector and wait_min_matches > 0:
            deadline = time.time() + (timeout / 1000.0)
            while time.time() < deadline:
                try:
                    count = page.locator(wait_selector).count()
                except Exception:
                    count = 0
                if count >= wait_min_matches:
                    selector_ok = True
                    break
                page.mouse.wheel(0, 2000)
                self.sleep_fn(0.5)

        # Skip heavy settle when the primary selector already matched cleanly
        if settle_ms:
            if scroll_to_load or wait_min_matches or not selector_ok:
                self.sleep_fn(settle_ms / 1000.0)
            else:
                self.sleep_fn(min(float(settle_ms), 500.0) / 1000.0)
        return page.content()

    def _scroll_page(self, page: Page) -> None:
        try:
            for _ in range(6):
                page.mouse.wheel(0, 2500)
                self.sleep_fn(0.35)
            page.evaluate("window.scrollTo(0, 0)")
        except Exception:
            logger.debug("Scroll-to-load failed", exc_info=False)

    def _log_directory_diagnostics(self, page: Page, url: str, browser_cfg: dict) -> None:
        """Log a sample of anchors when a directory yields zero faculty."""
        try:
            hrefs = page.eval_on_selector_all(
                "a[href]",
                "els => els.slice(0, 40).map(a => [a.getAttribute('href') || '', (a.textContent || '').trim().slice(0, 60)])",
            )
        except Exception:
            hrefs = []
        wait_sel = browser_cfg.get("directory_wait") or browser_cfg.get("profile_links") or ""
        match_count = 0
        if wait_sel:
            try:
                match_count = page.locator(wait_sel).count()
            except Exception:
                match_count = -1
        logger.warning(
            "Directory diagnostics for %s: wait_selector=%r matches=%s; sample anchors=%s",
            url,
            wait_sel,
            match_count,
            hrefs[:15],
        )
