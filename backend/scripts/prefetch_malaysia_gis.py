import argparse
from .fetch_industrial_zones import fetch_industrial_zones
from .gis_catalog import write_catalog
from .malaysia_places import ALL_AVAILABLE_PLACES, REGION_PLACES
from .plot_industrial_zones import plot_industrial_zones


def prefetch_places(places):
    results = []

    for index, place in enumerate(places, start=1):
        print(f"[{index}/{len(places)}] Fetching {place}...")
        output_path, feature_count = fetch_industrial_zones(place=place)
        print(f"  Saved {feature_count} features to {output_path}")

        plot_path = None
        plot_warning = None
        try:
            plot_path, _ = plot_industrial_zones(place=place)
            print(f"  Saved plot to {plot_path}")
        except Exception as exc:
            plot_warning = str(exc)
            print(f"  Plot warning: {plot_warning}")

        results.append({
            "place": place,
            "feature_count": feature_count,
            "source_file": str(output_path),
            "plot_file": str(plot_path) if plot_path else None,
            "plot_warning": plot_warning,
        })

    return results


def main():
    parser = argparse.ArgumentParser(description="Prefetch industrial-zone GIS data for Malaysia regions.")
    parser.add_argument(
        "--include-country",
        action="store_true",
        help="Also fetch the whole-country Malaysia dataset.",
    )
    args = parser.parse_args()

    places = ALL_AVAILABLE_PLACES if args.include_country else REGION_PLACES
    results = prefetch_places(places)
    catalog_path, catalog = write_catalog(places=places)

    print("")
    print(f"Completed {len(results)} places.")
    print(f"Catalog saved to {catalog_path}")
    print(f"Ready datasets: {catalog['ready_count']} / {catalog['total_count']}")


if __name__ == "__main__":
    main()
