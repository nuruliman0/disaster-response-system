"""
Fetch national OSM shelter candidates for the dedicated Shelters page.

This script intentionally keeps shelter candidates separate from emergency
responders. It targets the categories recommended for evacuation use:
public halls/community centres, schools, universities/colleges, and stadiums.

Output: datasets/raw/osm_shelter_candidates_raw.geojson
"""

import time
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import Point


ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "datasets" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_PATH = RAW_DIR / "osm_shelter_candidates_raw.geojson"

OVERPASS_URLS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)

MALAYSIA_BBOX = "1.0,99.0,7.5,119.5"

SHELTER_QUERIES = [
    ("public_hall", 1, 'nwr["amenity"="community_centre"]'),
    ("public_hall", 1, 'nwr["amenity"="conference_centre"]'),
    ("school", 2, 'nwr["amenity"="school"]'),
    ("university", 3, 'nwr["amenity"="university"]'),
    ("university", 3, 'nwr["amenity"="college"]'),
    ("stadium", 4, 'nwr["leisure"="stadium"]'),
    ("stadium", 4, 'nwr["leisure"="sports_centre"]'),
]


def build_query(filter_block: str, bbox: str) -> str:
    return f"""
[out:json][timeout:180];
(
  {filter_block}({bbox});
);
out center tags;
""".strip()


def fetch_one(category: str, priority: int, filter_block: str, bbox: str, retries: int = 2):
    query = build_query(filter_block, bbox)
    headers = {
        "User-Agent": "IndustrialDisasterResponseSystem/1.0 academic shelter candidate fetch",
        "Accept": "application/json",
    }

    for url in OVERPASS_URLS:
        for attempt in range(1, retries + 1):
            try:
                response = requests.get(
                    url,
                    params={"data": query},
                    headers=headers,
                    timeout=240,
                )
                response.raise_for_status()
                elements = response.json().get("elements", [])
                print(f"{category:<12} {filter_block:<38} {len(elements):>6} records from {url}")
                return elements, category, priority
            except Exception as exc:
                wait = 8 * attempt
                print(f"{category} attempt {attempt} failed via {url}: {exc}. Retrying in {wait}s.")
                time.sleep(wait)

    print(f"{category} failed after all Overpass endpoints. Skipping this filter.")
    return [], category, priority


def element_to_record(element: dict, category: str, priority: int) -> dict | None:
    tags = element.get("tags", {}) or {}
    element_type = element.get("type", "")

    if element_type == "node":
        latitude = element.get("lat")
        longitude = element.get("lon")
    elif element_type in ("way", "relation"):
        centre = element.get("center", {}) or {}
        latitude = centre.get("lat")
        longitude = centre.get("lon")
    else:
        return None

    if latitude is None or longitude is None:
        return None
    if not (1.0 <= float(latitude) <= 7.5 and 99.0 <= float(longitude) <= 119.5):
        return None

    return {
        "osm_id": f"{element_type[0].upper()}{element.get('id')}",
        "name": tags.get("name") or tags.get("name:en") or tags.get("official_name") or "",
        "shelter_category": category,
        "priority_tier": priority,
        "amenity": tags.get("amenity", ""),
        "leisure": tags.get("leisure", ""),
        "building": tags.get("building", ""),
        "operator": tags.get("operator", ""),
        "operator_type": tags.get("operator:type", ""),
        "address": tags.get("addr:full") or tags.get("addr:street", ""),
        "city": tags.get("addr:city", ""),
        "state": tags.get("addr:state", ""),
        "district": tags.get("addr:district", ""),
        "phone": tags.get("phone") or tags.get("contact:phone", ""),
        "capacity": tags.get("capacity", ""),
        "lat": float(latitude),
        "lon": float(longitude),
        "data_source": "OSM_SHELTER_CANDIDATE",
    }


def fetch_all_shelter_candidates(bbox: str = MALAYSIA_BBOX, output_path: Path = OUTPUT_PATH) -> Path:
    print(f"Fetching national shelter candidates for bbox={bbox}")
    records = []

    for category, priority, filter_block in SHELTER_QUERIES:
        elements, fetched_category, fetched_priority = fetch_one(category, priority, filter_block, bbox)
        for element in elements:
            record = element_to_record(element, fetched_category, fetched_priority)
            if record:
                records.append(record)
        time.sleep(1.5)

    print(f"Total raw records: {len(records)}")
    if not records:
        print("No records fetched. Existing shelter candidate file was not changed.")
        return output_path

    df = pd.DataFrame(records).drop_duplicates(subset=["osm_id"])
    geometry = [Point(row.lon, row.lat) for row in df.itertuples()]
    gdf = gpd.GeoDataFrame(df, geometry=geometry, crs="EPSG:4326")
    gdf.to_file(output_path, driver="GeoJSON")

    print(f"Saved {len(df)} shelter candidates to {output_path}")
    print(df.groupby(["priority_tier", "shelter_category"]).size().to_string())
    return output_path


if __name__ == "__main__":
    fetch_all_shelter_candidates()
