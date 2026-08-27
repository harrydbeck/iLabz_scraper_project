#!/usr/bin/env bash
# Smoke scrape for closed feedback loop. Intended to run in Terminal.app.
set -euo pipefail
cd "$(dirname "$0")"
source .venv/bin/activate

CYCLE="${1:-cycle}"
MAX_PROFILES="${2:-12}"
OUT="output/${CYCLE}_smoke.txt"
DONE="output/${CYCLE}_done.txt"

ARM_CHROME="$(ls -d "$HOME"/Library/Caches/ms-playwright/chromium-*/chrome-mac-arm64/Google\ Chrome\ for\ Testing.app/Contents/MacOS/Google\ Chrome\ for\ Testing 2>/dev/null | sort -r | head -1 || true)"
if [[ -n "${ARM_CHROME}" && -x "${ARM_CHROME}" ]]; then
  export PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH="$ARM_CHROME"
  echo "Using Chromium: $ARM_CHROME" | tee "$OUT"
fi

echo "${CYCLE}_START $(date)" | tee -a "$OUT"
set +e
python scrape.py --max-profiles "$MAX_PROFILES" 2>&1 | tee -a "$OUT"
status=${PIPESTATUS[0]}
set -e
echo "${CYCLE}_EXIT:$status" | tee -a "$OUT"
echo "Finished at $(date) (exit=$status)" | tee -a "$OUT"
echo "exit=$status finished=$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$DONE"
exit "$status"
