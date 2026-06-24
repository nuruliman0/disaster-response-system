"""
preprocess_facilities.py
------------------------
Merges raw datasets from Phase 1 into a single training-ready CSV:
  datasets/processed/shelter_candidates.csv

Feature engineering:
  - lat, lon
  - facility_type / shelter_category / priority_tier
  - capacity_score          (proxy based on facility type)
  - dist_nearest_industrial_km
  - dist_nearest_hospital_km
  - population_density_5km  (from OpenDOSM district data)
  - has_road_access         (True for all OSM-sourced, hospitals always True)
  - is_government_managed   (operator:type == government)

Synthetic target label (occupancy_level) for Logistic Regression:
  "Available"      → P1–P2, good capacity, near industrial zone
  "Near Capacity"  → P3, medium capacity
  "Overcrowded"    → P4 only, low capacity, high pop density
"""

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

# ── paths ──────────────────────────────────────────────────────────────────────
ROOT        = Path(__file__).resolve().parents[2]
RAW_DIR     = ROOT / "datasets" / "raw"
PROC_DIR    = ROOT / "datasets" / "processed"
PROC_DIR.mkdir(parents=True, exist_ok=True)

HOTOSM_PATH     = RAW_DIR / "hotosm_health_facilities.geojson"
OSM_PATH        = RAW_DIR / "osm_facilities_raw.geojson"
POPULATION_PATH = RAW_DIR / "population_by_district.csv"
IND_ZONES_PATH  = ROOT / "backend" / "data" / "industrial_zones.geojson"

OUTPUT_PATH = PROC_DIR / "shelter_candidates.csv"

# ── capacity score lookup ──────────────────────────────────────────────────────
CAPACITY_SCORE = {
    "hospital":         5,
    "stadium":          5,
    "university":       5,
    "convention_centre":4,
    "college":          4,
    "hotel":            4,
    "military_barracks":4,
    "fire_station":     3,
    "police_station":   3,
    "sports_centre":    3,
    "community_centre": 3,
    "clinic":           2,
    "occupational_health":2,
    "health_facility":  2,
    "pharmacy":         2,
    "motel":            2,
    "civil_defence":    2,
    "government_office":2,
    "mosque":           2,
    "church":           2,
    "temple":           2,
    "warehouse":        1,
}


def load_raw_datasets() -> gpd.GeoDataFrame:
    """Load and combine HOTOSM + Overpass datasets."""
    gdfs = []

    if HOTOSM_PATH.exists():
        gdf = gpd.read_file(HOTOSM_PATH)
        # Ensure standard columns
        for col in ["shelter_category", "priority_tier", "data_source", "lat", "lon"]:
            if col not in gdf.columns:
                gdf[col] = None
        gdfs.append(gdf[["shelter_category", "priority_tier", "data_source",
                          "lat", "lon", "geometry", "name",
                          *(c for c in ["operator", "operator_type", "state", "city"] if c in gdf.columns)]])
        print(f"   HOTOSM: {len(gdf)} records")
    else:
        print(f"   ⚠️  HOTOSM file not found: {HOTOSM_PATH}")

    if OSM_PATH.exists():
        gdf2 = gpd.read_file(OSM_PATH)
        for col in ["shelter_category", "priority_tier", "data_source", "lat", "lon"]:
            if col not in gdf2.columns:
                gdf2[col] = None
        cols2 = ["shelter_category", "priority_tier", "data_source",
                  "lat", "lon", "geometry", "name",
                  *(c for c in ["operator", "operator_type", "state", "city", "capacity", "rooms"] if c in gdf2.columns)]
        gdfs.append(gdf2[cols2])
        print(f"   OSM Overpass: {len(gdf2)} records")
    else:
        print(f"   ⚠️  OSM file not found: {OSM_PATH}")

    if not gdfs:
        raise FileNotFoundError(
            "No raw datasets found. Run fetch_hotosm_health.py and fetch_osm_facilities.py first."
        )

    combined = pd.concat(gdfs, ignore_index=True)
    combined = combined.dropna(subset=["lat", "lon"])
    combined["lat"] = pd.to_numeric(combined["lat"], errors="coerce")
    combined["lon"] = pd.to_numeric(combined["lon"], errors="coerce")
    combined = combined.dropna(subset=["lat", "lon"])

    geometry = [Point(r.lon, r.lat) for r in combined.itertuples()]
    gdf_all = gpd.GeoDataFrame(combined, geometry=geometry, crs="EPSG:4326")
    print(f"   Combined total: {len(gdf_all)} records")
    return gdf_all


def load_industrial_zones() -> gpd.GeoDataFrame | None:
    """Load industrial zone polygons."""
    for path in [IND_ZONES_PATH, ROOT / "data" / "industrial_zones.geojson"]:
        if path.exists():
            gdf = gpd.read_file(path)
            print(f"   Industrial zones: {len(gdf)} polygons from {path.name}")
            return gdf
    print("   ⚠️  industrial_zones.geojson not found — dist_industrial set to 999")
    return None


def nearest_distance_km(points_gdf: gpd.GeoDataFrame, targets_gdf: gpd.GeoDataFrame) -> np.ndarray:
    """
    Compute nearest distance in km from each point in points_gdf to any
    geometry in targets_gdf using centroids.
    """
    # Project both to EPSG:3857 (metric)
    pts  = points_gdf.to_crs("EPSG:3857")
    tgts = targets_gdf.to_crs("EPSG:3857").geometry.centroid

    distances = np.full(len(pts), np.inf)
    for i, pt in enumerate(pts.geometry):
        d = tgts.distance(pt).min()
        distances[i] = d / 1000.0  # → km
    return distances


def add_population_density(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    Approximate population density using OpenDOSM district/state data.
    Matches shelters to their state via the 'state' column, or falls back
    to a hardcoded state density table.
    """
    # ── Hardcoded fallback: state-level density (persons/km²) ─────────────────
    STATE_DENSITY = {
        "kuala lumpur":     8600, "w.p. kuala lumpur":   8600,
        "putrajaya":        2300, "w.p. putrajaya":      2300,
        "labuan":            950, "w.p. labuan":          950,
        "selangor":         1000,
        "pulau pinang":     1700,
        "melaka":            580,
        "johor":             210,
        "perak":             130,
        "kedah":             200,
        "negeri sembilan":   230,
        "pahang":             45,
        "terengganu":         95,
        "kelantan":          110,
        "perlis":            310,
        "sabah":              55,
        "sarawak":            25,
    }

    # ── Try OpenDOSM CSV ───────────────────────────────────────────────────────
    dosm_state_density = {}
    if POPULATION_PATH.exists():
        try:
            pop_df = pd.read_csv(POPULATION_PATH)
            # Filter to overall rows (no breakdown by sex/age/ethnicity)
            mask = (
                (pop_df.get("sex", pd.Series("both", index=pop_df.index)).str.lower() == "both") &
                (pop_df.get("age", pd.Series("overall", index=pop_df.index)).str.lower() == "overall") &
                (pop_df.get("ethnicity", pd.Series("overall", index=pop_df.index)).str.lower() == "overall")
            )
            overall = pop_df[mask].copy()
            # Get most recent year per state
            if "date" in overall.columns:
                overall["year"] = pd.to_datetime(overall["date"], errors="coerce").dt.year
                overall = overall.sort_values("year", ascending=False)
            overall["state_key"] = overall["state"].str.lower().str.strip()
            # Aggregate population by state
            state_pop = overall.groupby("state_key")["population"].sum()
            # Build density from known areas (km²)
            STATE_AREA = {
                "selangor": 8104, "w.p. kuala lumpur": 243,
                "w.p. putrajaya": 49, "johor": 19166,
                "perak": 21035, "pulau pinang": 1048,
                "melaka": 1664, "negeri sembilan": 6686,
                "pahang": 35965, "terengganu": 12955,
                "kelantan": 15021, "kedah": 9500,
                "perlis": 821, "sabah": 73997,
                "sarawak": 124450, "w.p. labuan": 91,
            }
            for state_key, pop in state_pop.items():
                area = STATE_AREA.get(state_key)
                if area:
                    dosm_state_density[state_key] = round(pop * 1000 / area, 1)  # CSV in thousands
            if dosm_state_density:
                print(f"   OpenDOSM: computed density for {len(dosm_state_density)} states")
        except Exception as exc:
            print(f"   ⚠️  OpenDOSM parse failed ({exc}) — using hardcoded fallback")

    merged = {**STATE_DENSITY, **dosm_state_density}  # DOSM overrides hardcoded

    # ── Map density to each shelter via state column ───────────────────────────
    gdf = gdf.copy()
    state_col = gdf.get("state", pd.Series("", index=gdf.index)).fillna("").str.lower().str.strip()

    def lookup_density(state_str: str) -> float:
        if not state_str:
            return 350.0
        for key, density in merged.items():
            if key in state_str or state_str in key:
                return density
        # Partial match fallback
        for key, density in merged.items():
            if any(word in state_str for word in key.split() if len(word) > 3):
                return density
        return 350.0  # national average fallback

    gdf["population_density_5km"] = state_col.apply(lookup_density)
    densities = gdf["population_density_5km"]
    print(f"   population_density_5km: min={densities.min():.0f}, "
          f"max={densities.max():.0f}, mean={densities.mean():.0f}")
    return gdf


def engineer_features(gdf: gpd.GeoDataFrame,
                       industrial_gdf: gpd.GeoDataFrame | None) -> pd.DataFrame:
    """Add all engineered features."""
    df = gdf.copy()

    # ── capacity_score ─────────────────────────────────────────────────────────
    df["capacity_score"] = df["shelter_category"].map(CAPACITY_SCORE).fillna(1).astype(int)

    # ── dist_nearest_industrial_km ─────────────────────────────────────────────
    if industrial_gdf is not None:
        df["dist_nearest_industrial_km"] = nearest_distance_km(gdf, industrial_gdf)
    else:
        df["dist_nearest_industrial_km"] = 999.0

    # ── dist_nearest_hospital_km ───────────────────────────────────────────────
    hospital_mask = df["shelter_category"] == "hospital"
    if hospital_mask.sum() > 0:
        hospital_gdf = gdf[hospital_mask].copy()
        df["dist_nearest_hospital_km"] = nearest_distance_km(gdf, hospital_gdf)
    else:
        df["dist_nearest_hospital_km"] = 999.0

    # ── has_road_access ────────────────────────────────────────────────────────
    # All OSM / HOTOSM records are addressable; assume road access = True
    df["has_road_access"] = True

    # ── is_government_managed ─────────────────────────────────────────────────
    op_type = df.get("operator_type", pd.Series("", index=df.index)).fillna("")
    operator = df.get("operator", pd.Series("", index=df.index)).fillna("").str.lower()
    gov_keywords = ["government", "kerajaan", "kementerian", "jabatan", "moh", "bomba"]
    df["is_government_managed"] = (
        op_type.str.lower().str.contains("government", na=False)
        | operator.str.contains("|".join(gov_keywords), na=False)
        | df["shelter_category"].isin(["hospital", "fire_station", "police_station",
                                        "civil_defence", "military_barracks",
                                        "government_office"])
    )

    # ── priority_tier as int ───────────────────────────────────────────────────
    df["priority_tier"] = pd.to_numeric(df["priority_tier"], errors="coerce").fillna(4).astype(int)

    return df


def assign_occupancy_label(row) -> str:
    """
    Synthetic target label for Logistic Regression.

    Logic grounded in domain knowledge from the proposal:
      - P1/P2 (hospitals, fire stations, police) are designed for emergencies
        → "Available"  (dedicated emergency capacity)
      - P3 (hotels, stadiums, universities, community centres) are large
        temporary accommodation options → "Near Capacity" during mass evacuation
      - P4 (mosques, warehouses, temples) are low-capacity community spaces:
        · Very low capacity (score=1) or within 10 km of industrial zone
          → "Overcrowded" (overwhelmed quickly during evacuation)
        · Otherwise → "Near Capacity"

    This ensures all three classes appear in the training data.
    """
    tier  = int(row["priority_tier"])
    cap   = int(row["capacity_score"])
    dist  = float(row["dist_nearest_industrial_km"])

    if tier <= 2:
        return "Available"

    if tier == 3:
        return "Near Capacity"

    # tier == 4
    if cap <= 1:                          # warehouses, tiny facilities
        return "Overcrowded"
    if dist < 10.0:                       # close to industrial zone
        return "Overcrowded"
    if dist < 25.0:                       # moderate proximity
        return "Near Capacity"
    return "Near Capacity"               # far from industrial zone


def preprocess(output_path: Path = OUTPUT_PATH) -> Path:
    print("🔧  Loading raw datasets…")
    gdf = load_raw_datasets()

    print("🔧  Loading industrial zones…")
    ind_gdf = load_industrial_zones()

    print("🔧  Computing population density…")
    gdf = add_population_density(gdf)

    print("🔧  Engineering features…")
    df = engineer_features(gdf, ind_gdf)

    print("🔧  Assigning occupancy labels…")
    df["occupancy_level"] = df.apply(assign_occupancy_label, axis=1)

    # ── final column selection ─────────────────────────────────────────────────
    final_cols = [
        "name", "shelter_category", "priority_tier",
        "lat", "lon",
        "capacity_score",
        "dist_nearest_industrial_km",
        "dist_nearest_hospital_km",
        "population_density_5km",
        "has_road_access",
        "is_government_managed",
        "occupancy_level",
        "data_source",
        *(c for c in ["state", "city", "address", "phone"] if c in df.columns),
    ]
    df_out = df[[c for c in final_cols if c in df.columns]].copy()

    # drop rows missing core numeric features
    df_out = df_out.dropna(subset=["lat", "lon", "capacity_score"])
    df_out = df_out.reset_index(drop=True)

    print(f"\n✅  Final dataset: {len(df_out)} rows × {len(df_out.columns)} columns")
    print("\nLabel distribution:")
    print(df_out["occupancy_level"].value_counts().to_string())
    print("\nCategory distribution:")
    print(df_out["shelter_category"].value_counts().head(20).to_string())

    df_out.to_csv(output_path, index=False)
    print(f"\n💾  Saved → {output_path}")
    return output_path


if __name__ == "__main__":
    preprocess()
