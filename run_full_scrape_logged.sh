#!/usr/bin/env bash
# Full scrape intended to run outside Cursor sandbox (Terminal.app / launchctl).
set -euo pipefail
cd "$(dirname "$0")"
source .venv/bin/activate

DONE="output/full_scrape_done.txt"
LOG="output/full_scrape_run.txt"
rm -f "$DONE"

ARM_CHROME="$(ls -d "$HOME"/Library/Caches/ms-playwright/chromium-*/chrome-mac-arm64/Google\ Chrome\ for\ Testing.app/Contents/MacOS/Google\ Chrome\ for\ Testing 2>/dev/null | sort -r | head -1 || true)"
if [[ -n "${ARM_CHROME}" && -x "${ARM_CHROME}" ]]; then
  export PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH="$ARM_CHROME"
  echo "Using Chromium: $ARM_CHROME" | tee "$LOG"
fi

# Ensure seatbelt env from Cursor does not leak into this process
unset CURSOR_SANDBOX || true

echo "FULL_SCRAPE_START $(date)" | tee -a "$LOG"
set +e
./run_full_scrape.sh 2>&1 | tee -a "$LOG"
status=${PIPESTATUS[0]}
set -e
echo "FULL_SCRAPE_EXIT:$status" | tee -a "$LOG"
echo "Finished at $(date) (exit=$status)" | tee -a "$LOG"
echo "exit=$status finished=$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$DONE"
exit "$status"
