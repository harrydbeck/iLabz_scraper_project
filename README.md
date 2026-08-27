# IB Outreach List Scraper

Build a deduplicated Excel list of IB / business-school faculty from `sources.csv`.

Directories include SC Moore, NYU Stern, Georgetown, Miami, Kelley, MSU Broad (optional), Wharton Mgmt, McCombs, Carlson, plus HBS (optional), UVA Darden, Rice Business, MIT Sloan, Fuqua, Kellogg, Haas, UCLA Anderson, Kenan-Flagler, Michigan Ross (Yale SOM / Columbia optional).

Smoke the 10 primary new schools from Terminal.app:

```bash
./smoke_new_schools.sh
```

## Setup (Terminal.app only)

Playwright Chromium often crashes inside Cursor’s sandbox. Use a normal terminal:

```bash
cd ~/Projects/ib-outreach-list
./setup_browser.sh
source .venv/bin/activate
```

## Smoke test

```bash
python scrape.py --max-profiles 15
```

Confirm the log shows `Launching Chromium from ...chrome-mac-arm64...` and non-zero counts for schools you care about.

## Full scrape

```bash
./run_full_scrape.sh
```

Expect tens of minutes. Do not close the terminal.

## Outputs

| File | When |
|------|------|
| `output/master_list_YYYYMMDD_HHMMSS.xlsx` | Every run (timestamped archive) |
| `output/master_list.xlsx` | Only when every non-manual source succeeds with &gt;0 rows, or with `--force-overwrite` |
| `output/master_list_incomplete_*.xlsx` | When any faculty directory failed / returned zero |
| `output/scrape_log.txt` | Append-only run log |

Exit code is `1` on incomplete scrapes unless `--force-overwrite` is set.

## Useful flags

- `--max-profiles N` — limit cards/profiles per source (testing)
- `--headed` — show the browser
- `--force-overwrite` — replace `master_list.xlsx` even if some sources failed
- `--delay SEC` — pause between navigations (default 2.5)
- `--browser` — force Playwright for every directory source

## Manual entries

Paste real rows into `manual_entries.csv`. Placeholder `@example.edu` / “Example University” rows are skipped automatically.

## School selectors

Per-site CSS/mode overrides live in `parsers/domain_overrides.py` (`listing` / `profiles` / `hybrid`).

## LinkedIn profile matching

`enrich_linkedin.py` finds a candidate LinkedIn profile URL for each row in an
existing workbook (e.g. a `filter_list.py` output) and records a 0-100
confidence score plus a breakdown of how it was scored. It never connects to
linkedin.com directly — LinkedIn's User Agreement prohibits automated
scraping and actively blocks it. Instead it searches via the Google Custom
Search JSON API and scores candidates using only the search result's
title/snippet text (name, institution, and title/department overlap).

Requires two environment variables, set before running:

```bash
export GOOGLE_CSE_API_KEY="..."   # Google Cloud Console -> APIs & Services -> Credentials
export GOOGLE_CSE_CX="..."        # https://programmablesearchengine.google.com -> your search engine's ID
```

The free tier covers 100 queries/day; beyond that it's $5 per 1,000 queries.

```bash
# Cheap dry run first — hand-check a few real results before spending quota
python enrich_linkedin.py --input output/filtered_international-business_....xlsx --limit 3

# Full run
python enrich_linkedin.py --input output/filtered_international-business_....xlsx
```

Rows where no candidate confidently matches (`--min-confidence`, default 55)
are left with a blank `linkedin_url` rather than a possibly-wrong guess —
`linkedin_match_notes` records the best near-miss for manual review.
# iLabz_scraper_project
