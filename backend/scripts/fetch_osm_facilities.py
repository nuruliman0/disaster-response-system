"""
fetch_osm_facilities.py
-----------------------
Pulls Priority 2–4 shelter candidate facilities for Malaysia from the
Overpass API (OpenStreetMap).  Queries are batched by amenity type to
avoid timeouts.

Priority 2: Police, Fire Stations, Military Barracks, Civil Defence
Priority 3: Hotels, Community Centres, Stadiums, Universities, Conventions
Priority 4: Places of Worship, Government Offices, Warehouses

Output: datasets/raw/osm_facilities_raw.geojson
"""

import json
import time
from pathlib import Path

import requests
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

# ── paths ──────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "datasets" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_PATH = RAW_DIR / "osm_facilities_raw.geojson"

OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# ── query templates ────────────────────────────────────────────────────────────
# Each entry: (priority_tier, shelter_category, overpass_filter_block)
FACILITY_QUERIES = [
    # ── Priority 2 ─────────────────────────────────────────────────────────────
    (2, "police_station",    'nwr["amenity"="police"]'),
    (2, "fire_station",      'nwr["amenity"="fire_station"]'),
    (2, "military_barracks", 'nwr["military"="barracks"]'),
    (2, "civil_defence",     'nwr["amenity"="civil_defence"]'),
    # ── Priority 3 ─────────────────────────────────────────────────────────────
    (3, "hotel",             'nwr["tourism"="hotel"]'),
    (3, "motel",             'nwr["tourism"="motel"]'),
    (3, "community_centre",  'nwr["amenity"="community_centre"]'),
    (3, "stadium",           'nwr["leisure"="stadium"]'),
    (3, "sports_centre",     'nwr["leisure"="sports_centre"]'),
    (3, "university",        'nwr["amenity"="university"]'),
    (3, "college",           'nwr["amenity"="college"]'),
    (3, "convention_centre", 'nwr["amenity"="conference_centre"]'),
    # ── Priority 4 ─────────────────────────────────────────────────────────────
    (4, "mosque",            'nwr["amenity"="place_of_worship"]["religion"="muslim"]'),
    (4, "temple",            'nwr["amenity"="place_of_worship"]["religion"="hindu"]'),
    (4, "church",            'nwr["amenity"="place_of_worship"]["religion"="christian"]'),
    (4, "government_office", 'nwr["office"="government"]'),
    (4, "warehouse",         'nwr["building"="warehouse"]'),
]

# Selangor + KL + Putrajaya bounding box (fast; covers the main industrial belt)
# Extend to Malaysia bbox (1.0,99.6,7.4,119.3) for national scope
BBOX = "2.5,101.0,3.9,102.0"   # Selangor / KL / Putrajaya


def build_query(filter_block: str, bbox: str) -> str:
    return f"""
[out:json][timeout:90];
(
  {filter_block}({bbox});
);
out center tags;
""".strip()


def fetch_one(priority: int, category: str, filter_block: str, bbox: str, retries: int = 3):
    query = build_query(filter_block, bbox)
    headers = {
        "User-Agent": "DisasterResponseSystem/1.0 (academic research; nurul.nabiha@student.uitm.edu.my)",
        "Accept": "application/json",
    }
    for attempt in range(retries):
        try:
            resp = requests.get(
                OVERPASS_URL,
                params={"data": query},
                headers=headers,
                timeout=120,
            )
            resp.raise_for_status()
            elements = resp.json().get("elements", [])
            print(f"   [{priority}] {category:<22} → {len(elements):>5} elements")
            return elements, category, priority
        except Exception as exc:
            wait = 10 * (attempt + 1)
            print(f"   ⚠️  {category} attempt {attempt+1} failed ({exc}). Retrying in {wait}s…")
            time.sleep(wait)
    print(f"   ❌ {category} failed after {retries} attempts — skipping.")
    return [], category, priority


def element_to_record(el: dict, category: str, priority: int) -> dict | None:
    """Convert a raw Overpass element to a flat dict with lat/lon."""
    tags = el.get("tags", {})
    etype = el.get("type", "")

    if etype == "node":
        lat, lon = el.get("lat"), el.get("lon")
    elif etype in ("way", "relation"):
        center = el.get("center", {})
        lat, lon = center.get("lat"), center.get("lon")
    else:
        return None

    if lat is None or lon is None:
        return None

    # Malaysia bounds check
    if not (1.0 <= lat <= 7.5 and 99.0 <= lon <= 119.5):
        return None

    return {
        "osm_id":          f"{etype[0].upper()}{el.get('id')}",
        "name":            tags.get("name") or tags.get("name:en") or "",
        "shelter_category": category,
        "priority_tier":   priority,
        "amenity":         tags.get("amenity", ""),
        "tourism":         tags.get("tourism", ""),
        "leisure":         tags.get("leisure", ""),
        "office":          tags.get("office", ""),
        "military":        tags.get("military", ""),
        "building":        tags.get("building", ""),
        "religion":        tags.get("religion", ""),
        "operator":        tags.get("operator", ""),
        "operator_type":   tags.get("operator:type", ""),
        "address":         tags.get("addr:full") or tags.get("addr:street", ""),
        "city":            tags.get("addr:city", ""),
        "state":           tags.get("addr:state", ""),
        "phone":           tags.get("phone") or tags.get("contact:phone", ""),
        "capacity":        tags.get("capacity", ""),
        "rooms":           tags.get("rooms", ""),   # hotels
        "stars":           tags.get("stars", ""),   # hotels
        "lat":             lat,
        "lon":             lon,
        "data_source":     "OSM_OVERPASS",
    }


def fetch_all_facilities(bbox: str = BBOX, output_path: Path = OUTPUT_PATH) -> Path:
    print(f"🌍  Fetching OSM facilities for bbox={bbox}")
    all_records: list[dict] = []

    for priority, category, filter_block in FACILITY_QUERIES:
        elements, cat, pri = fetch_one(priority, category, filter_block, bbox)
        for el in elements:
            rec = element_to_record(el, cat, pri)
            if rec:
                all_records.append(rec)
        time.sleep(1.5)  # polite delay between queries

    print(f"\n📦  Total raw records: {len(all_records)}")

    if not all_records:
        print("⚠️  No records fetched. Check bbox or Overpass availability.")
        return output_path

    df = pd.DataFrame(all_records)
    df = df.drop_duplicates(subset=["osm_id"])
    print(f"   After dedup: {len(df)} records")

    # Build GeoDataFrame
    geometry = [Point(row.lon, row.lat) for row in df.itertuples()]
    gdf = gpd.GeoDataFrame(df, geometry=geometry, crs="EPSG:4326")

    gdf.to_file(output_path, driver="GeoJSON")
    print(f"✅  Saved → {output_path}")

    # Summary by category
    print("\n📊  Summary by category:")
    print(df.groupby(["priority_tier", "shelter_category"]).size().to_string())

    return output_path


if __name__ == "__main__":
    import sys
    # Allow overriding bbox from command line: python fetch_osm_facilities.py national
    if len(sys.argv) > 1 and sys.argv[1] == "national":
        BBOX = "1.0,99.6,7.4,119.3"
        print("🗺️  Using NATIONAL bbox (this will take longer)…")
    fetch_all_facilities(bbox=BBOX)
