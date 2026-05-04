#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${1:-http://127.0.0.1:5000}"

# Color codes
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${BLUE}==========================================================${NC}"
echo -e "${YELLOW}       Incident -> Alert Workflow Demo${NC}"
echo -e "${BLUE}==========================================================${NC}"
sleep 1

echo -e "\n${BLUE}[1] Logging in as Admin...${NC}"
LOGIN_RESPONSE="$(curl -sS -X POST "$BASE_URL/api/login" \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}')"

TOKEN="$(python3 -c "import sys, json; print(json.loads(sys.stdin.read()).get('token',''))" <<< "$LOGIN_RESPONSE")"

if [[ -z "$TOKEN" ]]; then
  echo -e "${RED}❌ Login failed. Ensure the server is running.${NC}"
  exit 1
fi
echo -e "${GREEN}✅ Logged in successfully.${NC}"
sleep 1

AUTH_HEADER="Authorization: Bearer $TOKEN"

echo -e "\n${BLUE}[2] Creating a new 'High Severity' Incident...${NC}"
sleep 1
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
echo -e "${GREEN}✅ Incident Created (ID: $INCIDENT_ID)${NC}"
sleep 2

echo -e "\n${BLUE}[3] Checking Active Alerts...${NC}"
sleep 1
ALERTS_RESPONSE="$(curl -sS -X GET "$BASE_URL/api/alerts/active" -H "$AUTH_HEADER")"
python3 -c "
import sys, json
alerts = json.loads(sys.stdin.read())
print(f'Found {len(alerts)} active alerts in total.')
demo_alert = [a for a in alerts if a['location_name'] == 'Demo Zone Alpha']
if demo_alert:
    print('\033[0;32m✅ SYSTEM AUTO-GENERATED ALERT FOUND:\033[0m')
    print(f'   Location: \033[1;33m{demo_alert[0][\"location_name\"]}\033[0m')
    print(f'   Severity: \033[1;33m{demo_alert[0][\"alert_type\"]}\033[0m')
    print(f'   Message:  \033[1;33m{demo_alert[0][\"message\"]}\033[0m')
else:
    print('\033[0;31m❌ Auto-generated alert NOT found!\033[0m')
" <<< "$ALERTS_RESPONSE"
sleep 2

echo -e "\n${BLUE}[4] Resolving the Incident...${NC}"
sleep 1
NOW=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
UPDATE_PAYLOAD="{\"resolved_at\": \"$NOW\"}"
curl -sS -X PUT "$BASE_URL/api/incidents/$INCIDENT_ID" \
  -H "Content-Type: application/json" \
  -H "$AUTH_HEADER" \
  -d "$UPDATE_PAYLOAD" > /dev/null
echo -e "${GREEN}✅ Incident marked as resolved.${NC}"
sleep 2

echo -e "\n${BLUE}[5] Checking Active Alerts Again...${NC}"
sleep 1
ALERTS_RESPONSE_2="$(curl -sS -X GET "$BASE_URL/api/alerts/active" -H "$AUTH_HEADER")"
python3 -c "
import sys, json
alerts = json.loads(sys.stdin.read())
demo_alert = [a for a in alerts if a['location_name'] == 'Demo Zone Alpha']
if not demo_alert:
    print('\033[0;32m✅ SYSTEM AUTO-RESOLVED THE ALERT.\033[0m')
else:
    print('\033[0;31m❌ Alert is still active!\033[0m')
" <<< "$ALERTS_RESPONSE_2"
sleep 1

echo -e "\n${BLUE}==========================================================${NC}"
echo -e "${GREEN} Demo Complete.${NC}"
echo -e "${BLUE}==========================================================${NC}"
