#!/usr/bin/env bash
# Full IB outreach scrape. Run from a normal Terminal.app window (not Cursor agent).
set -euo pipefail
cd "$(dirname "$0")"
source .venv/bin/activate

# Prefer Apple Silicon Chromium via glob (no hardcoded Playwright build id)
ARM_CHROME="$(ls -d "$HOME"/Library/Caches/ms-playwright/chromium-*/chrome-mac-arm64/Google\ Chrome\ for\ Testing.app/Contents/MacOS/Google\ Chrome\ for\ Testing 2>/dev/null | sort -r | head -1 || true)"
if [[ -n "${ARM_CHROME}" && -x "${ARM_CHROME}" ]]; then
  export PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH="$ARM_CHROME"
  echo "Using Chromium: $ARM_CHROME"
fi

echo "Starting full scrape at $(date)"
set +e
python scrape.py "$@"
status=$?
set -e
echo "Finished at $(date) (exit=$status)"
echo "Latest outputs are under output/ (master_list.xlsx only updates when the run is complete,"
echo " unless you passed --force-overwrite)."
exit "$status"
