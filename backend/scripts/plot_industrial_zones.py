from pathlib import Path
import matplotlib.pyplot as plt
import geopandas as gpd
import osmnx as ox
from .fetch_industrial_zones import DEFAULT_PLACE, build_output_path, load_industrial_zones

PLOTS_DIR = Path(__file__).resolve().parents[1] / "data" / "plots"


def build_plot_path(place=DEFAULT_PLACE):
    place_key = build_output_path(place).stem.replace("industrial_zones", "").strip("_")
    suffix = f"_{place_key}" if place_key else ""
    return PLOTS_DIR / f"industrial_zones_map{suffix}.png"


def plot_industrial_zones(place=DEFAULT_PLACE, output_path=None):
    gdf = load_industrial_zones(place=place)
    place_boundary = ox.geocode_to_gdf(place)
    malaysia_boundary = ox.geocode_to_gdf("Malaysia")

    output_path = Path(output_path) if output_path is not None else build_plot_path(place)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    named_zones = gdf.dropna(subset=["name"]).copy()
    if not named_zones.empty:
        named_zones["plot_area"] = named_zones.to_crs(3857).area
        top_labels = named_zones.nlargest(6, "plot_area")
    else:
        top_labels = named_zones

    fig, (ax_country, ax_detail) = plt.subplots(
        1, 2, figsize=(15, 8), gridspec_kw={"width_ratios": [1, 1.8]}
    )

    short_place_name = place.split(",")[0].strip()
    malaysia_boundary.plot(ax=ax_country, color="#e7e5e4", edgecolor="#a8a29e", linewidth=0.8)
    place_boundary.plot(ax=ax_country, color="#fb923c", edgecolor="#c2410c", linewidth=1.2)
    ax_country.set_title(f"Where {short_place_name} Is in Malaysia", fontsize=13, pad=10)
    ax_country.set_axis_off()

    place_boundary.boundary.plot(ax=ax_detail, color="#57534e", linewidth=1.2)
    place_boundary.plot(ax=ax_detail, color="#f5f5f4", edgecolor="none", alpha=0.95)
    gdf.plot(ax=ax_detail, color="#d97706", edgecolor="#92400e", linewidth=0.35, alpha=0.95)

    for _, row in top_labels.iterrows():
        point = row.geometry.representative_point()
        ax_detail.annotate(
            row["name"],
            xy=(point.x, point.y),
            xytext=(4, 4),
            textcoords="offset points",
            fontsize=8,
            color="#431407",
            bbox={"boxstyle": "round,pad=0.15", "fc": "#ffedd5", "ec": "none", "alpha": 0.9},
        )

    ax_detail.set_title(f"Industrial Zones in {place}", fontsize=14, pad=10)
    ax_detail.set_xlabel("Longitude")
    ax_detail.set_ylabel("Latitude")
    ax_detail.grid(color="#d6d3d1", linewidth=0.5, alpha=0.6)
    ax_detail.set_aspect("equal")

    minx, miny, maxx, maxy = gdf.total_bounds
    pad_x = (maxx - minx) * 0.15
    pad_y = (maxy - miny) * 0.15
    ax_detail.set_xlim(minx - pad_x, maxx + pad_x)
    ax_detail.set_ylim(miny - pad_y, maxy + pad_y)

    fig.suptitle(f"Industrial Landuse from OpenStreetMap: {place}", fontsize=16, y=0.98)
    fig.tight_layout()
    fig.savefig(output_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return output_path, len(gdf)


if __name__ == "__main__":
    output_path, feature_count = plot_industrial_zones()
    print(f"Saved plot for {feature_count} features to {output_path}")
