from datetime import UTC, datetime
from pathlib import Path
import geopandas as gpd
from .fetch_industrial_zones import build_output_path, slugify_place
from .malaysia_places import REGION_PLACES
from .plot_industrial_zones import build_plot_path

CATALOG_PATH = Path(__file__).resolve().parents[1] / "data" / "industrial_zones_catalog.json"


def _timestamp(path):
    return datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat()


def build_catalog_entry(place):
    data_path = build_output_path(place)
    plot_path = build_plot_path(place)
    data_exists = data_path.exists()
    plot_exists = plot_path.exists()

    feature_count = None
    named_zone_count = None
    last_updated = None

    if data_exists:
        gdf = gpd.read_file(data_path)
        feature_count = len(gdf)
        if "name" in gdf.columns:
            named_zone_count = len({
                str(name).strip()
                for name in gdf["name"].dropna().tolist()
                if str(name).strip()
            })
        else:
            named_zone_count = 0
        last_updated = _timestamp(data_path)

    if plot_exists:
        plot_updated = _timestamp(plot_path)
        if last_updated is None or plot_updated > last_updated:
            last_updated = plot_updated

    return {
        "place": place,
        "place_key": slugify_place(place),
        "data_exists": data_exists,
        "plot_exists": plot_exists,
        "feature_count": feature_count,
        "named_zone_count": named_zone_count,
        "source_file": str(data_path),
        "plot_file": str(plot_path),
        "last_updated": last_updated,
    }


def build_catalog(places=None):
    places = places or REGION_PLACES
    entries = [build_catalog_entry(place) for place in places]
    ready_count = sum(1 for entry in entries if entry["data_exists"])

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "ready_count": ready_count,
        "total_count": len(entries),
        "entries": entries,
    }


def write_catalog(places=None, output_path=CATALOG_PATH):
    import json

    catalog = build_catalog(places=places)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(catalog, indent=2), encoding="utf-8")
    return output_path, catalog


if __name__ == "__main__":
    output_path, catalog = write_catalog()
    print(f"Saved catalog for {catalog['ready_count']} of {catalog['total_count']} places to {output_path}")
