#!/usr/bin/env bash
# Prints the public HTTPS link of the Cloudflare quick tunnel + a QR code for the judges' phones.
set -euo pipefail
for i in $(seq 1 30); do
  URL=$(docker compose logs tunnel 2>/dev/null | grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' | tail -n1 || true)
  [ -n "${URL:-}" ] && break; sleep 2
done
[ -n "${URL:-}" ] || { echo "Tunnel not up. Start it: docker compose --profile standard --profile public up -d"; exit 1; }
echo "Public link: $URL"
python3 - "$URL" <<'PY' || echo "(pip install qrcode to print a QR code)"
import sys, qrcode
q = qrcode.QRCode(border=1); q.add_data(sys.argv[1]); q.make(); q.print_ascii(invert=True)
PY
