#!/bin/sh
# One-time setup for browser-based scraping (Playwright + Chromium).
# Run this in Terminal.app on Apple Silicon (not inside a Cursor sandbox).
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
cd "$ROOT"

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi

. .venv/bin/activate
pip install -r requirements.txt
playwright install chromium

ARM_CHROME="$(ls -d "$HOME"/Library/Caches/ms-playwright/chromium-*/chrome-mac-arm64/Google\ Chrome\ for\ Testing.app/Contents/MacOS/Google\ Chrome\ for\ Testing 2>/dev/null | sort -r | head -1 || true)"
if [ -n "$ARM_CHROME" ] && [ -x "$ARM_CHROME" ]; then
  echo "Chromium installed at: $ARM_CHROME"
else
  echo "WARNING: Expected arm64 Chromium not found. Check: playwright install chromium"
fi

echo ""
echo "Browser scraping is ready. In Terminal.app run:"
echo "  cd $ROOT"
echo "  source .venv/bin/activate"
echo "  python scrape.py --max-profiles 15"
echo ""
echo "Then for a full scrape:"
echo "  ./run_full_scrape.sh"
echo ""
echo "Incomplete runs write output/master_list_incomplete_*.xlsx and exit 1"
echo "without overwriting master_list.xlsx (use --force-overwrite to replace)."
