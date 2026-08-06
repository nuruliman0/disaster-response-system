#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${1:-http://127.0.0.1:5000}"
TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/drs-demo-smoke.XXXXXX")"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "Running API smoke checks against $BASE_URL"

request_json() {
  local path="$1"
  local output="$2"
  local status

  status="$(curl -sS -o "$output" -w '%{http_code}' "$BASE_URL$path" -H "$AUTH_HEADER")"
  if [[ "$status" != "200" ]]; then
    echo "$path failed with HTTP $status"
    cat "$output"
    exit 1
  fi
}

HEALTH_STATUS="$(curl -sS -o "$TMP_DIR/health.json" -w '%{http_code}' "$BASE_URL/api/health")"
if [[ "$HEALTH_STATUS" != "200" ]]; then
  echo "Health check failed with HTTP $HEALTH_STATUS"
  cat "$TMP_DIR/health.json"
  exit 1
fi
echo "Health: OK"

LOGIN_RESPONSE="$(curl -sS -X POST "$BASE_URL/api/login" \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}')"

TOKEN="$(printf '%s' "$LOGIN_RESPONSE" | python3 -c '
import json,sys
data=json.loads(sys.stdin.read())
print(data.get("token",""))
')"

if [[ -z "$TOKEN" ]]; then
  echo "Login failed."
  echo "$LOGIN_RESPONSE"
  exit 1
fi

echo "Login: OK"

AUTH_HEADER="Authorization: Bearer $TOKEN"

request_json "/api/shelters" "$TMP_DIR/shelters.json"
request_json "/api/resources" "$TMP_DIR/resources.json"
request_json "/api/incidents" "$TMP_DIR/incidents.json"
request_json "/api/alerts" "$TMP_DIR/alerts.json"
request_json "/api/industrial-zones/catalog" "$TMP_DIR/catalog.json"

SMOKE_TMP_DIR="$TMP_DIR" python3 - <<'PY'
import json
import os
from pathlib import Path

root = Path(os.environ["SMOKE_TMP_DIR"])

def load(name):
    return json.loads((root / name).read_text())

def count_records(payload):
    if isinstance(payload, list):
        return len(payload)
    for key in ("shelters", "resources", "incidents", "alerts", "items"):
        if isinstance(payload.get(key), list):
            return len(payload[key])
    return 0

shelters = load("shelters.json")
resources = load("resources.json")
incidents = load("incidents.json")
alerts = load("alerts.json")
catalog = load("catalog.json")

print(f"Shelters: {count_records(shelters)}")
print(f"Resources: {count_records(resources)}")
print(f"Incidents: {count_records(incidents)}")
print(f"Alerts: {count_records(alerts)}")
print(f"GIS Coverage: {catalog.get('ready_count', 0)} / {catalog.get('total_count', 0)} regions ready")
PY

echo "Smoke checks complete."
