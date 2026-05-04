#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${1:-http://127.0.0.1:5000}"

echo "=========================================================="
echo " Incident -> Alert Workflow Demo"
echo "=========================================================="

echo -e "\n[1] Logging in as Admin..."
LOGIN_RESPONSE="$(curl -sS -X POST "$BASE_URL/api/login" \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}')"

TOKEN="$(python3 -c "import sys, json; print(json.loads(sys.stdin.read()).get('token',''))" <<< "$LOGIN_RESPONSE")"

if [[ -z "$TOKEN" ]]; then
  echo "Login failed. Ensure the server is running."
  exit 1
fi
echo "✅ Logged in successfully."

AUTH_HEADER="Authorization: Bearer $TOKEN"

echo -e "\n[2] Creating a new 'High Severity' Incident..."
INCIDENT_PAYLOAD='{
  "incident_type": "chemical_spill",
  "location_name": "Demo Zone Alpha",
  "latitude": 3.14,
  "longitude": 101.69,
  "severity": "high",
  "victim_count": 15,
  "description": "Major spill detected, evacuation needed."
}'

INCIDENT_RESPONSE="$(curl -sS -X POST "$BASE_URL/api/incidents" \
  -H "Content-Type: application/json" \
  -H "$AUTH_HEADER" \
  -d "$INCIDENT_PAYLOAD")"

INCIDENT_ID="$(python3 -c "import sys, json; print(json.loads(sys.stdin.read()).get('incident', {}).get('id', ''))" <<< "$INCIDENT_RESPONSE")"
echo "✅ Incident Created (ID: $INCIDENT_ID)"

echo -e "\n[3] Checking Active Alerts..."
ALERTS_RESPONSE="$(curl -sS -X GET "$BASE_URL/api/alerts/active" -H "$AUTH_HEADER")"
python3 -c "
import sys, json
alerts = json.loads(sys.stdin.read())
print(f'Found {len(alerts)} active alerts in total.')
demo_alert = [a for a in alerts if a['location_name'] == 'Demo Zone Alpha']
if demo_alert:
    print('✅ SYSTEM AUTO-GENERATED ALERT FOUND:')
    print(f'   Location: {demo_alert[0][\"location_name\"]}')
    print(f'   Severity: {demo_alert[0][\"alert_type\"]}')
    print(f'   Message:  {demo_alert[0][\"message\"]}')
else:
    print('❌ Auto-generated alert NOT found!')
" <<< "$ALERTS_RESPONSE"

echo -e "\n[4] Resolving the Incident..."
NOW=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
UPDATE_PAYLOAD="{\"resolved_at\": \"$NOW\"}"
curl -sS -X PUT "$BASE_URL/api/incidents/$INCIDENT_ID" \
  -H "Content-Type: application/json" \
  -H "$AUTH_HEADER" \
  -d "$UPDATE_PAYLOAD" > /dev/null
echo "✅ Incident marked as resolved."

echo -e "\n[5] Checking Active Alerts Again..."
ALERTS_RESPONSE_2="$(curl -sS -X GET "$BASE_URL/api/alerts/active" -H "$AUTH_HEADER")"
python3 -c "
import sys, json
alerts = json.loads(sys.stdin.read())
demo_alert = [a for a in alerts if a['location_name'] == 'Demo Zone Alpha']
if not demo_alert:
    print('✅ SYSTEM AUTO-RESOLVED THE ALERT.')
else:
    print('❌ Alert is still active!')
" <<< "$ALERTS_RESPONSE_2"

echo -e "\n=========================================================="
echo " Demo Complete."
echo "=========================================================="
