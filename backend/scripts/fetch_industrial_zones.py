from pathlib import Path
import re
import geopandas as gpd
import osmnx as ox
from .malaysia_places import DEFAULT_PLACE

TAGS = {"landuse": "industrial"}
DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def slugify_place(place):
    return re.sub(r"[^a-z0-9]+", "_", place.lower()).strip("_")


def build_output_path(place=DEFAULT_PLACE):
    if place == DEFAULT_PLACE:
        return DATA_DIR / "industrial_zones.geojson"
    return DATA_DIR / f"industrial_zones_{slugify_place(place)}.geojson"


OUTPUT_PATH = build_output_path(DEFAULT_PLACE)


def fetch_industrial_zones(place=DEFAULT_PLACE, output_path=None):
    if output_path is None:
        output_path = build_output_path(place)

    gdf = ox.features_from_place(place, TAGS)

    # Keep only mapped industrial areas, not points or lines.
    gdf = gdf[gdf.geometry.type.isin(["Polygon", "MultiPolygon"])]
    gdf = gdf.reset_index()

    available_columns = [column for column in ["name", "geometry"] if column in gdf.columns]
    gdf = gdf[available_columns]
    gdf = gdf[~gdf.geometry.is_empty]
    gdf = gdf.drop_duplicates()

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(output_path, driver="GeoJSON")
    return output_path, len(gdf)


def load_industrial_zones(path=None, place=DEFAULT_PLACE):
    path = Path(path) if path is not None else build_output_path(place)
    if not path.exists():
        raise FileNotFoundError(f"Industrial zones file not found: {path}")
    return gpd.read_file(path)


if __name__ == "__main__":
    output_path, feature_count = fetch_industrial_zones()
    print(f"Saved {feature_count} features to {output_path}")
