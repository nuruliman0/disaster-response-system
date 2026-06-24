"""
fetch_hotosm_health.py
----------------------
Downloads the Humanitarian OpenStreetMap Team (HOT) Malaysia Health Facilities
dataset from the HDX platform (updated regularly from OSM).

Covers Priority 1 facilities:
  - Hospitals (amenity=hospital)
  - Clinics / Health Centres (amenity=clinic, healthcare=*)
  - Pharmacies, Dentists, Doctors

Output: datasets/raw/hotosm_health_facilities.geojson
"""

import io
import json
import zipfile
from pathlib import Path

import requests
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, shape

# ── paths ──────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "datasets" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_PATH = RAW_DIR / "hotosm_health_facilities.geojson"

# ── download URL (GeoJSON zip from HDX / AWS S3) ───────────────────────────────
GEOJSON_ZIP_URL = (
    "https://production-raw-data-api.s3.amazonaws.com"
    "/ISO3/MYS/health_facilities/hotosm_mys_health_facilities_osm_geojson.zip"
)

# HOTOSM property field names (may vary between exports)
PROP_MAP = {
    "name":                    "name",
    "name_en":                 "name_en",
    "amenity":                 "amenity",
    "healthcare":              "healthcare",
    "healthcare_speciality":   "healthcare_speciality",
    "operator":                "operator",
    "operator_type":           "operator_type",
    "capacity_persons":        "capacity_persons",
    "addr_full":               "address",
    "addr_city":               "city",
    "adm1_name":               "state",   # state from HOTOSM admin boundary
    "adm2_name":               "district",
    "source":                  "osm_source",
}


def _geom_centroid(raw_geom: dict) -> tuple[float, float] | None:
    """Return (lat, lon) centroid from a GeoJSON geometry dict."""
    if raw_geom is None:
        return None
    try:
        geom = shape(raw_geom)
        if geom.is_empty:
            return None
        pt = geom.centroid
        return pt.y, pt.x   # lat, lon
    except Exception:
        return None


def _classify(props: dict) -> str:
    amenity    = str(props.get("amenity", "")).lower()
    healthcare = str(props.get("healthcare", "")).lower()

    if amenity == "hospital" or healthcare == "hospital":
        return "hospital"
    if amenity in ("clinic", "health_post") or healthcare in (
        "clinic", "health_centre", "centre", "general_practice"
    ):
        return "clinic"
    if amenity == "pharmacy" or healthcare == "pharmacy":
        return "pharmacy"
    if healthcare == "occupational_therapist":
        return "occupational_health"
    return "health_facility"


def download_hotosm_health(output_path: Path = OUTPUT_PATH) -> Path:
    print("⬇️  Downloading HOTOSM Malaysia Health Facilities (GeoJSON)…")
    resp = requests.get(GEOJSON_ZIP_URL, timeout=120)
    resp.raise_for_status()
    print(f"   Downloaded {len(resp.content) / 1024:.1f} KB")

    # Extract GeoJSON from zip
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        geojson_name = next(n for n in zf.namelist() if n.endswith(".geojson"))
        with zf.open(geojson_name) as f:
            raw_geojson = json.load(f)

    features = raw_geojson.get("features", [])
    print(f"   Raw features: {len(features)}")

    # ── Manual parse: flatten properties + extract centroid ───────────────────
    records = []
    for feat in features:
        props      = feat.get("properties") or {}
        raw_geom   = feat.get("geometry")
        centroid   = _geom_centroid(raw_geom)

        if centroid is None:
            continue
        lat, lon = centroid

        # Malaysia bounding box
        if not (1.0 <= lat <= 7.5 and 99.0 <= lon <= 119.5):
            continue

        row = {"lat": lat, "lon": lon}
        for src, dst in PROP_MAP.items():
            row[dst] = props.get(src, "")

        # Use name_en as fallback for name
        if not row.get("name") and row.get("name_en"):
            row["name"] = row["name_en"]

        row["shelter_category"] = _classify(props)
        row["priority_tier"]    = 1   # All HOTOSM health = Priority 1
        row["data_source"]      = "HOTOSM_HDX"
        records.append(row)

    print(f"   Valid records (in Malaysia): {len(records)}")

    if not records:
        raise RuntimeError("No valid records extracted from HOTOSM data.")

    df = pd.DataFrame(records)

    # ── Build proper GeoDataFrame ──────────────────────────────────────────────
    geometry = [Point(row.lon, row.lat) for row in df.itertuples()]
    gdf = gpd.GeoDataFrame(df, geometry=geometry, crs="EPSG:4326")

    gdf.to_file(output_path, driver="GeoJSON")
    print(f"✅  Saved → {output_path}")
    print("\n📊  Category breakdown:")
    print(df["shelter_category"].value_counts().to_string())
    return output_path


if __name__ == "__main__":
    download_hotosm_health()
