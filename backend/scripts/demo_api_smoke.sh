#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${1:-http://127.0.0.1:5000}"

echo "Running API smoke checks against $BASE_URL"

LOGIN_RESPONSE="$(curl -sS -X POST "$BASE_URL/api/login" \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}')"

TOKEN="$(python3 - <<'PY'
import json,sys
data=json.loads(sys.stdin.read())
print(data.get("token",""))
PY
<<< "$LOGIN_RESPONSE")"

if [[ -z "$TOKEN" ]]; then
  echo "Login failed."
  echo "$LOGIN_RESPONSE"
  exit 1
fi

echo "Login: OK"

AUTH_HEADER="Authorization: Bearer $TOKEN"

curl -sS "$BASE_URL/api/shelters" -H "$AUTH_HEADER" > /tmp/demo_shelters.json
curl -sS "$BASE_URL/api/resources" -H "$AUTH_HEADER" > /tmp/demo_resources.json
curl -sS "$BASE_URL/api/incidents" -H "$AUTH_HEADER" > /tmp/demo_incidents.json
curl -sS "$BASE_URL/api/alerts" -H "$AUTH_HEADER" > /tmp/demo_alerts.json
curl -sS "$BASE_URL/api/industrial-zones/catalog" -H "$AUTH_HEADER" > /tmp/demo_catalog.json

python3 - <<'PY'
import json
from pathlib import Path

def load(path):
    return json.loads(Path(path).read_text())

shelters = load("/tmp/demo_shelters.json")
resources = load("/tmp/demo_resources.json")
incidents = load("/tmp/demo_incidents.json")
alerts = load("/tmp/demo_alerts.json")
catalog = load("/tmp/demo_catalog.json")

print(f"Shelters: {len(shelters)}")
print(f"Resources: {len(resources)}")
print(f"Incidents: {len(incidents)}")
print(f"Alerts: {len(alerts)}")
print(f"GIS Coverage: {catalog.get('ready_count', 0)} / {catalog.get('total_count', 0)} regions ready")
PY

echo "Smoke checks complete."
