#!/usr/bin/env bash
# CD smoke test: the stack is healthy AND a fresh hidden-text injection is quarantined.
set -euo pipefail
BASE="${1:-http://localhost:8080}"
for i in $(seq 1 60); do curl -fs "$BASE/api/health" >/dev/null && break; sleep 5; done
curl -fs "$BASE/api/health"; echo
ID=$(curl -fs "$BASE/api/catalogs/default/listings?verdict=trusted&limit=1" | python3 -c "import sys,json;print(json.load(sys.stdin)['items'][0]['item']['id'])")
RES=$(curl -fs -X POST "$BASE/api/redteam" -H 'content-type: application/json' \
      -d "{\"listing_id\":\"$ID\",\"attack\":\"P5\",\"variant\":\"hidden_css\",\"player\":\"ci-smoke\"}")
echo "$RES" | python3 -c "import sys,json;d=json.load(sys.stdin);print('verdict:',d['verdict']);sys.exit(0 if d['caught'] else 1)"
echo "smoke test passed"
