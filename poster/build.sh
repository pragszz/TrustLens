#!/usr/bin/env bash
# Re-render the A1 poster PDF from poster.html (e.g. after filling in the Results numbers).
# Usage: bash poster/build.sh
set -euo pipefail
cd "$(dirname "$0")"
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
"$CHROME" --headless=new --disable-gpu --no-pdf-header-footer --virtual-time-budget=10000 \
  --print-to-pdf="$PWD/Caught_in_4K_poster_A1.pdf" "file://$PWD/poster.html" 2>/dev/null
# Overflow check: anything taller than A1 is clipped silently, so fail loudly instead.
probe=$("$CHROME" --headless=new --disable-gpu --window-size=2245,3179 --virtual-time-budget=8000 \
  --dump-dom "file://$PWD/poster.html" 2>/dev/null | grep -o 'data-probe="[^"]*"' || true)
echo "$probe"
case "$probe" in *"overflow=0 "*) echo "OK: Caught_in_4K_poster_A1.pdf (594 x 841 mm)";; *) echo "WARNING: content overflows the A1 page" >&2; exit 1;; esac
