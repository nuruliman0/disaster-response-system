# routes/geodata.py
import hashlib
import json
import math
from flask import jsonify, request, send_file
from .auth import login_required
from ..models.risk_data import HistoricalIncident, IndustrialZone
from ..models.user import db
from ..scripts.fetch_industrial_zones import (
    DEFAULT_PLACE,
    build_output_path,
    fetch_industrial_zones,
    load_industrial_zones,
    slugify_place,
)
from ..scripts.gis_catalog import build_catalog, write_catalog
from ..scripts.malaysia_places import ALL_AVAILABLE_PLACES, PLACE_GROUPS
from ..scripts.plot_industrial_zones import build_plot_path, plot_industrial_zones


SEVERITY_WEIGHTS = {
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}


def classify_risk(score):
    if score > 70:
        return "High"
    if score >= 40:
        return "Medium"
    return "Low"


def extract_state_name(place):
    return (place or "").split(",")[0].strip()


def haversine_km(lat1, lon1, lat2, lon2):
    radius = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    )
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def nearby_historical_summary(lat, lon, historical_incidents, radius_km=8):
    if lat is None or lon is None:
        return {"count": 0, "severity_weight": 0, "types": []}

    nearby = []
    severity_weight = 0
    incident_types = set()
    for incident in historical_incidents:
        if incident.latitude is None or incident.longitude is None:
            continue

        distance_km = haversine_km(lat, lon, incident.latitude, incident.longitude)
        if distance_km <= radius_km:
            nearby.append(incident)
            severity_weight += SEVERITY_WEIGHTS.get((incident.severity or "").lower(), 2)
            incident_types.add(incident.incident_type)

    return {
        "count": len(nearby),
        "severity_weight": severity_weight,
        "types": sorted(incident_types),
    }


def estimate_feature_risk(name, area_km2, historical_summary=None):
    """Risk score using GIS area, nearby incidents, and hazard-name indicators."""
    clean_name = name if isinstance(name, str) and name.strip() else "unnamed industrial zone"
    normalized_name = clean_name.strip().lower()
    digest = hashlib.sha256(normalized_name.encode("utf-8")).hexdigest()
    historical_summary = historical_summary or {"count": 0, "severity_weight": 0, "types": []}

    hazard_bonus = 0
    if any(keyword in normalized_name for keyword in ["chemical", "petro", "oil", "gas", "refinery"]):
        hazard_bonus += 18
    if any(keyword in normalized_name for keyword in ["industrial", "kilang", "factory"]):
        hazard_bonus += 8

    area_score = min(float(area_km2 or 0) * 8, 22)
    historical_score = min(historical_summary["severity_weight"] * 9, 34)
    proxy_score = int(digest[:2], 16) % 8 if historical_summary["count"] == 0 else 0
    score = round(min(95, 24 + area_score + historical_score + proxy_score + hazard_bonus), 1)

    return {
        "risk_score": score,
        "risk_level": classify_risk(score),
        "historical_incident_count": historical_summary["count"],
        "historical_incident_types": ", ".join(historical_summary["types"]),
        "area_km2": round(float(area_km2 or 0), 3),
    }


def get_feature_name(gdf, index):
    name = gdf.at[index, "name"] if "name" in gdf.columns else ""
    return name if isinstance(name, str) and name.strip() else "Unnamed industrial zone"


def get_centroids(gdf):
    try:
        return gdf.to_crs(3857).centroid.to_crs(4326)
    except Exception:
        return gdf.geometry.centroid


def clean_float(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else number


def enrich_risk_properties(gdf, place):
    enriched = gdf.copy()
    state_name = extract_state_name(place)
    historical_incidents = HistoricalIncident.query.filter(
        HistoricalIncident.state.ilike(state_name)
    ).all()

    try:
        areas = enriched.to_crs(3857).geometry.area / 1_000_000
    except Exception:
        areas = [0] * len(enriched)

    centroids = get_centroids(enriched)
    for index, area_km2, centroid in zip(enriched.index, areas, centroids):
        name = get_feature_name(enriched, index)
        summary = nearby_historical_summary(
            centroid.y,
            centroid.x,
            historical_incidents,
        )
        risk = estimate_feature_risk(name, area_km2, summary)
        for key, value in risk.items():
            enriched.at[index, key] = value
        enriched.at[index, "centroid_latitude"] = round(float(centroid.y), 6)
        enriched.at[index, "centroid_longitude"] = round(float(centroid.x), 6)

    return enriched


def sync_industrial_zones(gdf, place):
    place_key = slugify_place(place)
    synced_count = 0

    for _, row in gdf.iterrows():
        name = row.get("name")
        if not isinstance(name, str) or not name.strip():
            continue

        zone = IndustrialZone.query.filter_by(place_key=place_key, name=name.strip()).first()
        if zone is None:
            zone = IndustrialZone(place=place, place_key=place_key, name=name.strip())
            db.session.add(zone)

        zone.latitude = clean_float(row.get("centroid_latitude"))
        zone.longitude = clean_float(row.get("centroid_longitude"))
        zone.area_km2 = clean_float(row.get("area_km2")) or 0
        zone.risk_score = clean_float(row.get("risk_score")) or 0
        zone.risk_level = row.get("risk_level") or "Low"
        zone.historical_incident_count = int(row.get("historical_incident_count") or 0)
        synced_count += 1

    db.session.commit()
    return synced_count


def register_geodata_routes(app):

    @app.route('/api/industrial-zones/places', methods=['GET'])
    @login_required
    def get_recommended_places():
        return jsonify({
            'default_place': DEFAULT_PLACE,
            'places': ALL_AVAILABLE_PLACES,
            'groups': PLACE_GROUPS,
        })

    @app.route('/api/industrial-zones/catalog', methods=['GET'])
    @login_required
    def get_catalog():
        return jsonify(build_catalog())

    @app.route('/api/industrial-zones', methods=['GET'])
    @login_required
    def get_industrial_zones():
        place = request.args.get('place', DEFAULT_PLACE)
        output_path = build_output_path(place)

        if not output_path.exists():
            fallback_path = build_output_path(DEFAULT_PLACE)
            if fallback_path.exists():
                place = DEFAULT_PLACE
                output_path = fallback_path
            else:
                return jsonify({
                    'error': 'Industrial zones data not found',
                    'message': 'Run the fetch script or call the refresh endpoint first',
                    'place': place
                }), 404

        try:
            gdf = enrich_risk_properties(load_industrial_zones(path=output_path, place=place), place)
        except Exception as exc:
            return jsonify({
                'error': 'Industrial zones data could not be loaded',
                'details': str(exc),
                'source_file': str(output_path),
            }), 500
        synced_zone_count = sync_industrial_zones(gdf, place)
        geojson = json.loads(gdf.to_json())

        return jsonify({
            'place': place,
            'place_key': slugify_place(place),
            'feature_count': len(gdf),
            'named_zone_count': len({
                str(name).strip()
                for name in gdf["name"].dropna().tolist()
                if str(name).strip()
            }) if "name" in gdf.columns else 0,
            'source_file': str(output_path),
            'plot_file': str(build_plot_path(place)),
            'synced_zone_count': synced_zone_count,
            'geojson': geojson
        })

    @app.route('/api/industrial-zones/geojson', methods=['GET'])
    @login_required
    def get_industrial_zones_geojson():
        place = request.args.get('place', DEFAULT_PLACE)
        output_path = build_output_path(place)

        if not output_path.exists():
            fallback_path = build_output_path(DEFAULT_PLACE)
            if fallback_path.exists():
                place = DEFAULT_PLACE
                output_path = fallback_path
            else:
                return jsonify({
                    'error': 'Industrial zones data not found',
                    'message': 'Run the fetch script or call the refresh endpoint first',
                    'place': place
                }), 404

        gdf = enrich_risk_properties(load_industrial_zones(path=output_path, place=place), place)
        return jsonify(json.loads(gdf.to_json()))

    @app.route('/api/industrial-zones/plot', methods=['GET'])
    @login_required
    def get_industrial_zones_plot():
        place = request.args.get('place', DEFAULT_PLACE)
        plot_path = build_plot_path(place)

        if not plot_path.exists():
            return jsonify({
                'error': 'Industrial zones plot not found',
                'message': 'Refresh this place first to generate the image',
                'place': place
            }), 404

        return send_file(plot_path, mimetype='image/png')

    @app.route('/api/industrial-zones/refresh', methods=['POST'])
    @login_required
    def refresh_industrial_zones():
        data = request.get_json(silent=True) or {}
        place = request.args.get('place') or data.get('place', DEFAULT_PLACE)

        try:
            output_path, feature_count = fetch_industrial_zones(place=place)
        except Exception as exc:
            cached_path = build_output_path(place)
            if cached_path.exists():
                return jsonify({
                    'message': 'Using cached industrial zones because live refresh failed',
                    'place': place,
                    'place_key': slugify_place(place),
                    'feature_count': None,
                    'source_file': str(cached_path),
                    'refresh_warning': str(exc),
                    'cached': True,
                }), 200
            return jsonify({
                'error': 'Failed to fetch industrial zones',
                'details': str(exc)
            }), 500

        plot_path = build_plot_path(place)
        plot_warning = None
        try:
            plot_path, _ = plot_industrial_zones(place=place)
        except Exception as exc:
            plot_warning = str(exc)

        _, catalog = write_catalog()

        return jsonify({
            'message': 'Industrial zones updated',
            'place': place,
            'place_key': slugify_place(place),
            'feature_count': feature_count,
            'source_file': str(output_path),
            'plot_file': str(plot_path),
            'plot_warning': plot_warning,
            'catalog_ready_count': catalog['ready_count'],
            'catalog_total_count': catalog['total_count'],
        })
