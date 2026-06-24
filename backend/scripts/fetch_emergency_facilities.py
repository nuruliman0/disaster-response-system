"""
Fetch police and fire stations from OpenStreetMap Overpass and import to DB.

Use this to fill coordinate gaps where official Malaysian open datasets provide
counts/names but not complete latitude/longitude points.

Usage:
    venv/bin/python -m backend.scripts.fetch_emergency_facilities johor
"""

import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app import app
from backend.models.shelter import Shelter
from backend.models.user import db


OVERPASS_URL = "https://overpass-api.de/api/interpreter"

STATE_BBOXES = {
    "johor": ("Johor", "1.15,102.45,2.85,104.65"),
    "melaka": ("Melaka", "2.05,102.05,2.55,102.55"),
    "selangor": ("Selangor", "2.50,100.90,3.90,102.10"),
    "kuala_lumpur": ("Kuala Lumpur (FT)", "3.00,101.55,3.30,101.85"),
}

FACILITY_QUERIES = [
    ("police_station", 'nwr["amenity"="police"]'),
    ("fire_station", 'nwr["amenity"="fire_station"]'),
]

CAPACITY_BY_TYPE = {
    "police_station": 200,
    "fire_station": 150,
}


def build_query(filter_block, bbox):
    return f"""
[out:json][timeout:120];
(
  {filter_block}({bbox});
);
out center tags;
""".strip()


def fetch_overpass(category, filter_block, bbox):
    response = requests.get(
        OVERPASS_URL,
        params={"data": build_query(filter_block, bbox)},
        headers={
            "User-Agent": "DisasterResponseSystem/1.0 academic project",
            "Accept": "application/json",
        },
        timeout=150,
    )
    response.raise_for_status()
    return response.json().get("elements", [])


def element_location(element):
    if element.get("type") == "node":
        return element.get("lat"), element.get("lon")
    center = element.get("center") or {}
    return center.get("lat"), center.get("lon")


def element_name(element, category, lat, lon):
    tags = element.get("tags") or {}
    name = tags.get("name") or tags.get("name:en")
    if name:
        return name.strip()
    return f"{category.replace('_', ' ').title()} ({lat:.4f},{lon:.4f})"


def import_elements(state_name, category, elements):
    added = updated = skipped = 0
    with app.app_context():
        for element in elements:
            lat, lon = element_location(element)
            if lat is None or lon is None:
                skipped += 1
                continue

            lat = float(lat)
            lon = float(lon)
            name = element_name(element, category, lat, lon)
            tags = element.get("tags") or {}
            osm_id = f"{element.get('type', '')}:{element.get('id', '')}"

            shelter = Shelter.query.filter_by(name=name, shelter_type=category, state=state_name).first()
            if shelter is None:
                shelter = Shelter(name=name, shelter_type=category, state=state_name)
                db.session.add(shelter)
                added += 1
            else:
                updated += 1

            shelter.latitude = lat
            shelter.longitude = lon
            shelter.address = tags.get("addr:full") or tags.get("addr:street") or shelter.address
            shelter.district = tags.get("addr:district") or tags.get("addr:city") or shelter.district
            shelter.capacity = shelter.capacity or CAPACITY_BY_TYPE[category]
            shelter.current_occupancy = shelter.current_occupancy or 0
            shelter.facilities = (
                "security,food,water,wifi"
                if category == "police_station"
                else "security,food,water,decontamination"
            )
            shelter.has_security = True
            shelter.is_coordination_center = True
            shelter.has_decontamination_facility = category == "fire_station"
            shelter.source = "OSM_OVERPASS_EMERGENCY"
            shelter.source_url = f"https://www.openstreetmap.org/{osm_id}" if osm_id.strip(":") else "https://www.openstreetmap.org"

        db.session.commit()

    return added, updated, skipped


def fetch_state(state_key):
    if state_key not in STATE_BBOXES:
        raise ValueError(f"Unknown state key '{state_key}'. Available: {', '.join(sorted(STATE_BBOXES))}")

    state_name, bbox = STATE_BBOXES[state_key]
    print(f"Fetching emergency facilities for {state_name} bbox={bbox}")
    totals = {}
    for category, filter_block in FACILITY_QUERIES:
        elements = fetch_overpass(category, filter_block, bbox)
        added, updated, skipped = import_elements(state_name, category, elements)
        totals[category] = {
            "fetched": len(elements),
            "added": added,
            "updated": updated,
            "skipped": skipped,
        }
        print(f"{category}: fetched={len(elements)} added={added} updated={updated} skipped={skipped}")
        time.sleep(1.0)
    return totals


def main():
    state_key = sys.argv[1].lower().replace(" ", "_") if len(sys.argv) > 1 else "johor"
    fetch_state(state_key)


if __name__ == "__main__":
    main()
