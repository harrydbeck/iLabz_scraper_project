#!/usr/bin/env bash
# Smoke-test the 10 newly added business-school directories.
# Must run in Terminal.app (Cursor's sandbox blocks Playwright Chromium).
set -euo pipefail
cd "$(dirname "$0")"
source .venv/bin/activate

ARM_CHROME="$(ls -d "$HOME"/Library/Caches/ms-playwright/chromium-*/chrome-mac-arm64/Google\ Chrome\ for\ Testing.app/Contents/MacOS/Google\ Chrome\ for\ Testing 2>/dev/null | sort -r | head -1 || true)"
if [[ -n "${ARM_CHROME}" && -x "${ARM_CHROME}" ]]; then
  export PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH="$ARM_CHROME"
  echo "Using Chromium: $ARM_CHROME"
fi

echo "Starting new-schools smoke at $(date)"
set +e
python scrape.py --sources sources_new_schools.csv --max-profiles 10 "$@" 2>&1 | tee output/smoke_new_schools_terminal.txt
status=$?
set -e
echo "EXIT:$status" | tee -a output/smoke_new_schools_terminal.txt
echo "Finished at $(date) (exit=$status)"
echo "Note: do not use --force-overwrite unless you intend to replace master_list.xlsx."
exit "$status"
