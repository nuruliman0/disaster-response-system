# routes/shelters.py
import json
import math
import re
from pathlib import Path

from flask import request, jsonify
from sqlalchemy import func
from ..models.user import db
from ..models.shelter import Shelter
from .auth import login_required
from .schools import _load_district_data

# Build a quick lookup dict at import time
_schools_lookup = None
_shelter_candidate_cache = None
_responder_candidate_cache = None
_malaysia_boundary_cache = None
_malaysia_district_cache = None

OSM_FACILITIES_PATH = Path(__file__).resolve().parents[2] / "datasets" / "raw" / "osm_facilities_raw.geojson"
HOTOSM_FACILITIES_PATH = Path(__file__).resolve().parents[2] / "datasets" / "raw" / "hotosm_health_facilities.geojson"
OSM_SHELTER_CANDIDATES_PATH = Path(__file__).resolve().parents[2] / "datasets" / "raw" / "osm_shelter_candidates_raw.geojson"
MALAYSIA_DISTRICT_PATH = Path(__file__).resolve().parents[2] / "datasets" / "raw" / "malaysia.district.geojson"

SHELTER_TYPES = {
    "public_hall",
    "community_center",
    "community_centre",
    "conference_centre",
    "school",
    "university",
    "college",
    "stadium",
    "sports_centre",
}

RESPONDER_TYPES = {
    "hospital",
    "clinic",
    "fire_station",
    "police_station",
}

SHELTER_CATEGORY_MAP = {
    "public-hall": {"type": "public_hall", "category": "Public Hall - Primary Shelter"},
    "school": {"type": "school", "category": "School - Secondary Shelter"},
    "university": {"type": "university", "category": "University - Large-Scale Shelter"},
    "stadium": {"type": "stadium", "category": "Stadium - Mass Evacuation Shelter"},
}

RESPONDER_CATEGORY_MAP = {
    "medical-hospital": "hospital",
    "medical-clinic": "clinic",
    "responder-fire": "fire_station",
    "responder-police": "police_station",
}

SHELTER_CAPACITY_ESTIMATES = {
    "public_hall": 400,
    "school": 800,
    "university": 1500,
    "stadium": 5000,
}

MALAYSIA_STATES = {
    "johor",
    "kedah",
    "kelantan",
    "melaka",
    "malacca",
    "negeri sembilan",
    "pahang",
    "perak",
    "perlis",
    "pulau pinang",
    "penang",
    "sabah",
    "sarawak",
    "selangor",
    "terengganu",
    "w.p. kuala lumpur",
    "kuala lumpur",
    "w.p. labuan",
    "labuan",
    "w.p. putrajaya",
    "putrajaya",
}

STATE_CODE_NAMES = {
    "JHR": "Johor",
    "KDH": "Kedah",
    "KTN": "Kelantan",
    "MLK": "Melaka",
    "NSN": "Negeri Sembilan",
    "PHG": "Pahang",
    "PRK": "Perak",
    "PLS": "Perlis",
    "PNG": "Pulau Pinang",
    "SBH": "Sabah",
    "SWK": "Sarawak",
    "SGR": "Selangor",
    "TRG": "Terengganu",
    "KUL": "Kuala Lumpur",
    "LBN": "Labuan",
    "PJY": "Putrajaya",
}

LATIN_NAME_PATTERN = re.compile(r"[A-Za-z]")


def _has_readable_facility_name(name):
    """Keep Latin and mixed-script names; reject missing or non-Latin-only names."""
    return bool(LATIN_NAME_PATTERN.search(str(name or "").strip()))

def _get_schools_lookup():
    global _schools_lookup
    if _schools_lookup is None:
        data = _load_district_data()
        _schools_lookup = {
            (d['state'].lower(), d['district'].lower()): d
            for d in data
        }
    return _schools_lookup


def _normalise_shelter_type(properties):
    values = " ".join(str(properties.get(key, "")) for key in ("shelter_category", "amenity", "building", "leisure", "name")).lower()
    if "stadium" in values:
        return "stadium", "Stadium - Mass Evacuation Shelter"
    if "school" in values:
        return "school", "School - Secondary Shelter"
    if "university" in values or "college" in values:
        return "university", "University - Large-Scale Shelter"
    if "community_centre" in values or "community center" in values or "conference_centre" in values:
        return "public_hall", "Public Hall - Primary Shelter"
    if "sports_centre" in values or "sports center" in values:
        return "stadium", "Stadium - Mass Evacuation Shelter"
    return None, None


def _is_probable_singapore_spillover(latitude, longitude, state):
    state_value = (state or "").strip().lower()
    if state_value in MALAYSIA_STATES:
        return False
    try:
        lat = float(latitude)
        lng = float(longitude)
    except (TypeError, ValueError):
        return False
    return 1.15 <= lat <= 1.48 and 103.55 <= lng <= 104.15


def _get_malaysia_boundary():
    global _malaysia_boundary_cache
    if _malaysia_boundary_cache is not None:
        return _malaysia_boundary_cache
    if not MALAYSIA_DISTRICT_PATH.exists():
        _malaysia_boundary_cache = None
        return None
    try:
        from shapely.geometry import shape
        from shapely.ops import unary_union
        from shapely.prepared import prep

        data = json.loads(MALAYSIA_DISTRICT_PATH.read_text(encoding="utf-8"))
        geometries = [shape(feature["geometry"]) for feature in data.get("features", []) if feature.get("geometry")]
        _malaysia_boundary_cache = prep(unary_union(geometries)) if geometries else None
    except Exception:
        _malaysia_boundary_cache = None
    return _malaysia_boundary_cache


def _get_malaysia_districts():
    global _malaysia_district_cache
    if _malaysia_district_cache is not None:
        return _malaysia_district_cache
    if not MALAYSIA_DISTRICT_PATH.exists():
        _malaysia_district_cache = []
        return _malaysia_district_cache
    try:
        from shapely.geometry import shape

        data = json.loads(MALAYSIA_DISTRICT_PATH.read_text(encoding="utf-8"))
        districts = []
        for feature in data.get("features", []):
            geometry = feature.get("geometry")
            if not geometry:
                continue
            props = feature.get("properties", {}) or {}
            state_code = props.get("state")
            districts.append({
                "geometry": shape(geometry),
                "district": props.get("name") or "Not specified",
                "state": STATE_CODE_NAMES.get(state_code, state_code or "Not specified"),
            })
        _malaysia_district_cache = districts
    except Exception:
        _malaysia_district_cache = []
    return _malaysia_district_cache


def _locate_malaysia_admin(latitude, longitude):
    try:
        from shapely.geometry import Point

        point = Point(float(longitude), float(latitude))
    except Exception:
        return None

    for district in _get_malaysia_districts():
        try:
            if district["geometry"].covers(point):
                return {
                    "state": district["state"],
                    "district": district["district"],
                }
        except Exception:
            continue
    return None


def _is_malaysia_record(latitude, longitude, state):
    if _is_probable_singapore_spillover(latitude, longitude, state):
        return False
    boundary = _get_malaysia_boundary()
    try:
        from shapely.geometry import Point

        point = Point(float(longitude), float(latitude))
    except Exception:
        state_value = (state or "").strip().lower()
        return state_value in MALAYSIA_STATES
    if boundary is not None:
        return bool(boundary.covers(point))
    state_value = (state or "").strip().lower()
    return state_value in MALAYSIA_STATES


def _normalise_state_name(state):
    value = (state or "").strip()
    key = value.lower().replace(".", "").replace("w p", "wp")
    aliases = {
        "kuala lumpur (ft)": "Kuala Lumpur",
        "wp kuala lumpur": "Kuala Lumpur",
        "wpkuala lumpur": "Kuala Lumpur",
        "putrajaya (ft)": "Putrajaya",
        "wp putrajaya": "Putrajaya",
        "wpputrajaya": "Putrajaya",
        "labuan (ft)": "Labuan",
        "wp labuan": "Labuan",
        "wplabuan": "Labuan",
        "penang": "Pulau Pinang",
        "malacca": "Melaka",
    }
    return aliases.get(key, value or "Unknown")


def _normalise_district_name(district):
    value = (district or "").strip()
    key = value.lower().replace(".", "").replace("w p", "wp")
    aliases = {
        "wp kuala lumpur": "Kuala Lumpur",
        "wpkuala lumpur": "Kuala Lumpur",
        "wp putrajaya": "Putrajaya",
        "wpputrajaya": "Putrajaya",
        "wp labuan": "Labuan",
        "wplabuan": "Labuan",
    }
    return aliases.get(key, value or "Unknown")


def _classified_responder_rows(query=None):
    if query is None:
        query = _responder_query()

    rows = []
    for responder in query.all():
        if not _is_malaysia_record(responder.latitude, responder.longitude, responder.state):
            continue
        if not _has_readable_facility_name(responder.name):
            continue
        row = _responder_to_dict(responder)
        admin = _locate_malaysia_admin(responder.latitude, responder.longitude)
        if not admin or not admin.get("state") or not admin.get("district"):
            continue
        row["state"] = _normalise_state_name(admin["state"])
        row["district"] = _normalise_district_name(admin["district"])
        rows.append(row)
    rows.extend(_load_responder_candidates())
    return rows


def _load_responder_candidates():
    global _responder_candidate_cache
    if _responder_candidate_cache is not None:
        return _responder_candidate_cache

    candidates = []
    seen_candidate_ids = set()
    for path in [HOTOSM_FACILITIES_PATH, OSM_FACILITIES_PATH]:
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue

        for feature in data.get("features", []):
            properties = feature.get("properties", {}) or {}
            shelter_type = (properties.get("shelter_category") or properties.get("amenity") or properties.get("healthcare") or "").strip().lower()
            if shelter_type == "police":
                shelter_type = "police_station"
            if shelter_type not in RESPONDER_TYPES:
                continue

            lat = properties.get("lat")
            lng = properties.get("lon")
            if lat in (None, "") or lng in (None, ""):
                coordinates = ((feature.get("geometry") or {}).get("coordinates") or [])
                if len(coordinates) >= 2:
                    lng, lat = coordinates[0], coordinates[1]
            if lat in (None, "") or lng in (None, ""):
                continue
            if not _is_malaysia_record(lat, lng, properties.get("state")):
                continue

            candidate_id = f"{path.name}:{properties.get('osm_id') or properties.get('name') or f'{lat},{lng}'}"
            if candidate_id in seen_candidate_ids:
                continue
            seen_candidate_ids.add(candidate_id)

            admin = _locate_malaysia_admin(lat, lng)
            if not admin or not admin.get("state") or not admin.get("district"):
                continue
            state = _normalise_state_name(admin["state"])
            district = _normalise_district_name(admin["district"])
            name = (properties.get("name_en") or properties.get("name") or "").strip()
            if not _has_readable_facility_name(name):
                continue

            candidates.append({
                "id": None,
                "candidate_id": candidate_id,
                "name": name,
                "address": properties.get("address") or "",
                "latitude": float(lat),
                "longitude": float(lng),
                "shelter_type": shelter_type,
                "category": _format_responder_type_label(shelter_type),
                "contact_phone": properties.get("phone") or "",
                "state": state,
                "district": district,
                "source": properties.get("data_source") or "OSM/HOTOSM responder candidate",
                "record_scope": "responder_candidate",
                "navigation_link": f"https://www.google.com/maps?q={float(lat):.6f},{float(lng):.6f}",
            })

    _responder_candidate_cache = candidates
    return candidates


def _filter_responder_rows(rows, state_f="", district_f="", type_f="", search_f=""):
    if state_f:
        rows = [row for row in rows if (row.get("state") or "").lower() == state_f.lower()]
    if district_f:
        rows = [row for row in rows if (row.get("district") or "").lower() == district_f.lower()]
    if type_f:
        rows = [row for row in rows if (row.get("shelter_type") or "").lower() == type_f.lower()]
    if search_f:
        term = search_f.lower()
        rows = [
            row for row in rows
            if term in " ".join([
                str(row.get("name") or ""),
                str(row.get("address") or ""),
                str(row.get("district") or ""),
                str(row.get("state") or ""),
                str(row.get("shelter_type") or ""),
            ]).lower()
        ]
    return rows


def _responder_type_counts(rows):
    counts = dict((shelter_type, 0) for shelter_type in RESPONDER_TYPES)
    for row in rows:
        counts[row.get("shelter_type")] = counts.get(row.get("shelter_type"), 0) + 1
    return counts


def _responder_category_types(category_filter):
    selected_categories = [c.strip() for c in category_filter.split(',')]
    return [RESPONDER_CATEGORY_MAP[c] for c in selected_categories if c in RESPONDER_CATEGORY_MAP]


def _apply_responder_category_query(query, category_filter):
    if not category_filter:
        return query
    mapped_types = _responder_category_types(category_filter)
    if mapped_types:
        return query.filter(Shelter.shelter_type.in_(mapped_types))
    return query


def _apply_responder_type_query(query, type_f):
    if type_f:
        return query.filter(func.lower(Shelter.shelter_type) == type_f.lower())
    return query


def _apply_responder_search_query(query, search_f):
    if search_f:
        return query.filter(Shelter.name.ilike(f'%{search_f}%'))
    return query


def _apply_responder_db_filters(query, category_filter="", type_f="", search_f=""):
    query = _apply_responder_category_query(query, category_filter)
    query = _apply_responder_type_query(query, type_f)
    query = _apply_responder_search_query(query, search_f)
    return query


def _row_sort_key(row):
    return (row.get("state") or "", row.get("district") or "", row.get("name") or "")


def _format_responder_type_label(value):
    return (value or "unknown").replace("_", " ").title()


def _distance_km(lat1, lon1, lat2, lon2):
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


def _format_missing_responder_message(state_name, facility_type):
    return f"No {_format_responder_type_label(facility_type)} records currently available for {state_name}."


def _get_classified_responder_counts_by_state(category_filter="", search_f=""):
    rows = _classified_responder_rows()
    mapped_types = _responder_category_types(category_filter) if category_filter else []
    if mapped_types:
        rows = [row for row in rows if row.get("shelter_type") in mapped_types]
    rows = _filter_responder_rows(rows, search_f=search_f)
    counts = {}
    for row in rows:
        state_name = row.get("state") or "Unknown"
        counts[state_name] = counts.get(state_name, 0) + 1
    return counts


def _get_classified_responder_counts_by_district(state_filter="", category_filter="", search_f=""):
    rows = _classified_responder_rows()
    mapped_types = _responder_category_types(category_filter) if category_filter else []
    if mapped_types:
        rows = [row for row in rows if row.get("shelter_type") in mapped_types]
    rows = _filter_responder_rows(rows, state_f=state_filter, search_f=search_f)
    counts = {}
    for row in rows:
        district = row.get("district") or "Unknown"
        counts[district] = counts.get(district, 0) + 1
    return counts


def _get_classified_responder_counts_by_type():
    counts = {}
    for row in _classified_responder_rows():
        shelter_type = row.get("shelter_type") or "unknown"
        counts[shelter_type] = counts.get(shelter_type, 0) + 1
    return counts


def _get_classified_responder_coverage():
    emergency_types = ['police_station', 'fire_station', 'hospital', 'clinic']
    coverage = {}
    for row in _classified_responder_rows(Shelter.query.filter(Shelter.shelter_type.in_(emergency_types))):
        state_name = row.get("state") or "Unknown"
        coverage.setdefault(state_name, {facility_type: 0 for facility_type in emergency_types})
        coverage[state_name][row.get("shelter_type")] += 1

    gaps = []
    all_states = [state for state in coverage if state and state != "Unknown"]
    for state_name in sorted(all_states):
        row = coverage.get(state_name, {facility_type: 0 for facility_type in emergency_types})
        for facility_type in emergency_types:
            if row.get(facility_type, 0) == 0:
                gaps.append({
                    'state': state_name,
                    'shelter_type': facility_type,
                    'message': _format_missing_responder_message(state_name, facility_type),
                })

    return emergency_types, coverage, gaps


def _get_classified_responder_summary():
    rows = _classified_responder_rows()
    counts = _responder_type_counts(rows)
    states = {row.get("state") for row in rows if row.get("state")}
    return rows, counts, states


def _get_classified_responder_page(category_filter="", state_f="", district_f="", type_f="", search_f="", page=1, per_page=50):
    rows = _classified_responder_rows()
    mapped_types = _responder_category_types(category_filter) if category_filter else []
    if mapped_types:
        rows = [row for row in rows if row.get("shelter_type") in mapped_types]
    rows = _filter_responder_rows(rows, state_f=state_f, district_f=district_f, type_f=type_f, search_f=search_f)
    rows = sorted(rows, key=_row_sort_key)
    total = len(rows)
    responders = rows[(page - 1) * per_page:page * per_page]
    return total, responders


def _load_shelter_candidates():
    global _shelter_candidate_cache
    if _shelter_candidate_cache is not None:
        return _shelter_candidate_cache

    candidates = []
    seen_candidate_ids = set()
    source_paths = [
        OSM_SHELTER_CANDIDATES_PATH,
        OSM_FACILITIES_PATH,
    ]

    existing_paths = [path for path in source_paths if path.exists()]
    if not existing_paths:
        _shelter_candidate_cache = candidates
        return candidates

    for path in existing_paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue

        for feature in data.get("features", []):
            properties = feature.get("properties", {}) or {}
            shelter_type, category = _normalise_shelter_type(properties)
            if not shelter_type:
                continue

            lat = properties.get("lat")
            lng = properties.get("lon")
            if lat in (None, "") or lng in (None, ""):
                coordinates = ((feature.get("geometry") or {}).get("coordinates") or [])
                if len(coordinates) >= 2:
                    lng, lat = coordinates[0], coordinates[1]
            if lat in (None, "") or lng in (None, ""):
                continue
            if not _is_malaysia_record(lat, lng, properties.get("state")):
                continue

            candidate_id = properties.get("osm_id") or f"{lat},{lng}"
            if candidate_id in seen_candidate_ids:
                continue
            seen_candidate_ids.add(candidate_id)

            admin = _locate_malaysia_admin(lat, lng)
            if not admin or not admin.get("state") or not admin.get("district"):
                continue
            name = (properties.get("name_en") or properties.get("name") or "").strip()
            if not _has_readable_facility_name(name):
                continue
            capacity = int(properties.get("capacity") or SHELTER_CAPACITY_ESTIMATES.get(shelter_type, 300))
            candidates.append({
                "id": None,
                "candidate_id": candidate_id,
                "name": name,
                "address": properties.get("address") or "",
                "latitude": float(lat),
                "longitude": float(lng),
                "shelter_type": shelter_type,
                "category": category,
                "capacity": capacity,
                "capacity_basis": "Estimated by shelter category",
                "current_occupancy": 0,
                "available_space": capacity,
                "facilities": [],
                "has_hospital_bed": False,
                "hospital_bed_count": 0,
                "has_icu": False,
                "has_toxicology_lab": False,
                "has_decontamination_facility": False,
                "has_security": False,
                "is_coordination_center": False,
                "contact_phone": properties.get("phone") or "",
                "contact_email": "",
                "manager_name": "",
                "state": _normalise_state_name(admin["state"]),
                "district": _normalise_district_name(admin["district"]),
                "source": "OSM Shelter Candidate",
                "created_at": None,
                "updated_at": None,
                "record_scope": "candidate",
            })

    _shelter_candidate_cache = candidates
    return candidates


def _shelter_query():
    return Shelter.query.filter(Shelter.shelter_type.in_(SHELTER_TYPES))


def _responder_query():
    return Shelter.query.filter(Shelter.shelter_type.in_(RESPONDER_TYPES)).filter(
        ~(
            Shelter.latitude.between(1.15, 1.48)
            & Shelter.longitude.between(103.55, 104.15)
            & (
                Shelter.state.is_(None)
                | (Shelter.state == "")
                | (func.lower(Shelter.state) == "unknown")
                | (func.lower(Shelter.state) == "singapore")
            )
        )
    )


def _format_shelter(shelter):
    row = shelter.to_dict()
    row["record_scope"] = "registered"
    if row.get("shelter_type") in ("community_center", "community_centre"):
        row["shelter_type"] = "public_hall"
        row["category"] = row.get("category") or "Public Hall - Primary Shelter"
    row["capacity_basis"] = "Registered database value"
    return row


def _classified_shelter_rows():
    rows = []
    for shelter in _shelter_query().all():
        if not _has_readable_facility_name(shelter.name):
            continue
        admin = _locate_malaysia_admin(shelter.latitude, shelter.longitude)
        if not admin or not admin.get("state") or not admin.get("district"):
            continue
        row = _format_shelter(shelter)
        row["state"] = _normalise_state_name(admin["state"])
        row["district"] = _normalise_district_name(admin["district"])
        rows.append(row)
    return rows


def _all_classified_shelter_rows():
    return _classified_shelter_rows() + _load_shelter_candidates()


def _filter_rows(rows, state_f="", district_f="", type_f="", search_f="", category_filter=""):
    if category_filter:
        selected = [category.strip() for category in category_filter.split(",")]
        mapped_types = [
            SHELTER_CATEGORY_MAP[category]["type"]
            for category in selected
            if category in SHELTER_CATEGORY_MAP
        ]
        if mapped_types:
            rows = [row for row in rows if (row.get("shelter_type") or "").lower() in mapped_types]

    if state_f:
        rows = [row for row in rows if (row.get("state") or "").lower() == state_f.lower()]
    if district_f:
        rows = [row for row in rows if (row.get("district") or "").lower() == district_f.lower()]
    if type_f:
        rows = [row for row in rows if (row.get("shelter_type") or "").lower() == type_f.lower()]
    if search_f:
        term = search_f.lower()
        rows = [
            row for row in rows
            if term in " ".join([
                str(row.get("name") or ""),
                str(row.get("address") or ""),
                str(row.get("district") or ""),
                str(row.get("state") or ""),
            ]).lower()
        ]
    return rows


def _responder_to_dict(responder):
    row = responder.to_dict()
    row["record_scope"] = "responder"
    row["navigation_link"] = f"https://www.google.com/maps?q={responder.latitude:.6f},{responder.longitude:.6f}"
    row.pop("current_occupancy", None)
    row.pop("available_space", None)
    row.pop("capacity", None)
    return row

def register_shelter_routes(app):

    @app.route('/api/shelters/categories', methods=['GET'])
    def get_categories():
        """Get evacuation shelter categories for the public shelter page."""
        return jsonify([
            {
                'id': 'public-hall',
                'name': 'Public Halls',
                'color': '#006d77',
                'description': 'Primary shelters such as dewan orang ramai and community halls.',
                'shelter_type': 'public_hall',
                'priority': 1
            },
            {
                'id': 'school',
                'name': 'Schools',
                'color': '#1976d2',
                'description': 'Secondary shelters for short-term evacuation and temporary relief.',
                'shelter_type': 'school',
                'priority': 2
            },
            {
                'id': 'university',
                'name': 'Universities',
                'color': '#4f46e5',
                'description': 'Large-scale shelters with wider space and campus facilities.',
                'shelter_type': 'university',
                'priority': 3
            },
            {
                'id': 'stadium',
                'name': 'Stadiums',
                'color': '#7c2d12',
                'description': 'Mass evacuation shelters for high-volume displacement.',
                'shelter_type': 'stadium',
                'priority': 4
            },
        ])

    @app.route('/api/shelters/states', methods=['GET'])
    @login_required
    def get_shelter_states():
        """Return all unique states that have shelters, with counts."""
        category_filter = request.args.get('category', '').strip()
        search_f = request.args.get('search', '').strip()
        rows = _filter_rows(
            _all_classified_shelter_rows(),
            search_f=search_f,
            category_filter=category_filter,
        )
        counts = {}
        for row in rows:
            state_name = row.get("state") or "Not specified"
            counts[state_name] = counts.get(state_name, 0) + 1
        return jsonify([{'state': state, 'count': count} for state, count in sorted(counts.items())])

    @app.route('/api/shelters/districts', methods=['GET'])
    @login_required
    def get_shelter_districts():
        """Return districts for a given state, with counts.
           Query param: ?state=Selangor
        """
        state_filter = request.args.get('state', '').strip()
        category_filter = request.args.get('category', '').strip()
        search_f = request.args.get('search', '').strip()
        rows = _filter_rows(
            _all_classified_shelter_rows(),
            state_f=state_filter,
            search_f=search_f,
            category_filter=category_filter,
        )
        counts = {}
        for row in rows:
            district = row.get("district") or "Not specified"
            counts[district] = counts.get(district, 0) + 1
        return jsonify([{'district': district, 'count': count} for district, count in sorted(counts.items())])

    @app.route('/api/shelters/types', methods=['GET'])
    @login_required
    def get_shelter_types():
        """Return all unique shelter_type values with counts."""
        counts = {}
        for row in _all_classified_shelter_rows():
            shelter_type = row.get("shelter_type") or "unknown"
            counts[shelter_type] = counts.get(shelter_type, 0) + 1
        return jsonify([{'type': shelter_type, 'count': count} for shelter_type, count in sorted(counts.items(), key=lambda item: item[1], reverse=True)])

    @app.route('/api/responders/coverage', methods=['GET'])
    @app.route('/api/shelters/coverage', methods=['GET'])
    @login_required
    def get_shelter_coverage():
        """Coverage matrix by state and emergency responder type."""
        emergency_types, coverage, gaps = _get_classified_responder_coverage()

        return jsonify({
            'coverage': [
                {
                    'state': state_name,
                    'police_station': counts.get('police_station', 0),
                    'fire_station': counts.get('fire_station', 0),
                    'hospital': counts.get('hospital', 0),
                    'clinic': counts.get('clinic', 0),
                }
                for state_name, counts in sorted(coverage.items())
            ],
            'gaps': gaps,
            'method': 'Counts are based on imported emergency responder records. Hospitals, clinics, police stations and fire stations are not counted as evacuation shelters.',
        })

    @app.route('/api/shelters', methods=['GET'])
    @login_required
    def get_shelters():
        """
        List shelters with optional filters.
        Query params:
          category=medical-hospital,medical-clinic (comma-separated category IDs)
          state=Selangor
          district=Petaling
          type=hospital
          search=<name substring>
          page=1   (1-indexed, default 1)
          per_page=50 (default 50, max 200)
        """
        rows = _all_classified_shelter_rows()

        # Parse category filter
        category_filter = request.args.get('category', '').strip()
        state_f    = request.args.get('state', '').strip()
        district_f = request.args.get('district', '').strip()
        type_f     = request.args.get('type', '').strip()
        search_f   = request.args.get('search', '').strip()
        page       = max(1, int(request.args.get('page', 1)))
        per_page   = min(200, max(1, int(request.args.get('per_page', 50))))

        rows = _filter_rows(rows, state_f, district_f, type_f, search_f, category_filter)
        rows = sorted(rows, key=lambda row: (row.get("state") or "", row.get("district") or "", row.get("name") or ""))

        total = len(rows)
        shelters = rows[(page - 1) * per_page:page * per_page]

        return jsonify({
            'total':    total,
            'page':     page,
            'per_page': per_page,
            'pages':    (total + per_page - 1) // per_page,
            'shelters': shelters,
        })

    @app.route('/api/shelters/summary', methods=['GET'])
    @login_required
    def get_shelters_summary():
        from ..models.resource import Resource
        shelter_objects = _shelter_query().all()
        shelters = _classified_shelter_rows()
        candidates = _load_shelter_candidates()
        all_rows = shelters + candidates
        total_capacity  = sum(row.get("capacity") or 0 for row in all_rows)
        visible_shelter_ids = {row["id"] for row in shelters}
        visible_shelter_objects = [s for s in shelter_objects if s.id in visible_shelter_ids]
        total_occupancy = sum(s.current_occupancy or 0 for s in visible_shelter_objects)

        critical_shelters = 0
        available_shelters = 0

        for s in visible_shelter_objects:
            occupancy_rate = ((s.current_occupancy or 0) / s.capacity) if s.capacity and s.capacity > 0 else 0
            if occupancy_rate >= 0.9:
                critical_shelters += 1
            else:
                available_shelters += 1

        shelter_ids = [s.id for s in visible_shelter_objects]
        total_resources = Resource.query.filter(Resource.shelter_id.in_(shelter_ids)).count() if shelter_ids else 0

        return jsonify({
            'total_shelters':          len(all_rows),
            'registered_shelters':     len(shelters),
            'candidate_shelters':      len(candidates),
            'total_capacity':          total_capacity,
            'total_occupancy':         total_occupancy,
            'availability_percentage': round((1 - (total_occupancy / total_capacity)) * 100, 1) if total_capacity > 0 else 0,
            'total_resources_tracked': total_resources,
            'critical_shelter_count':  critical_shelters,
            'available_shelter_count': available_shelters,
        })

    @app.route('/api/shelters/<int:shelter_id>', methods=['GET'])
    @login_required
    def get_shelter(shelter_id):
        shelter = Shelter.query.get(shelter_id)
        if not shelter:
            return jsonify({'error': 'Shelter not found'}), 404
        return jsonify(shelter.to_dict())

    @app.route('/api/shelters', methods=['POST'])
    @login_required
    def create_shelter():
        data     = request.get_json()
        state    = data.get('state', '')
        district = data.get('district', '')

        new_shelter = Shelter(
            name=data['name'],
            address=data.get('address', ''),
            latitude=data['latitude'],
            longitude=data['longitude'],
            shelter_type=data.get('shelter_type', 'public_hall'),
            category=SHELTER_CATEGORY_MAP.get(data.get('category', 'public-hall'), {}).get('category', 'Public Hall - Primary Shelter'),
            capacity=data.get('capacity', 0),
            current_occupancy=data.get('current_occupancy', 0),
            facilities=','.join(data.get('facilities', [])),
            contact_phone=data.get('contact_phone', ''),
            state=state,
            district=district,
            source='Manual Entry',
        )

        db.session.add(new_shelter)
        db.session.commit()
        return jsonify({'message': 'Shelter created', 'shelter': new_shelter.to_dict()}), 201

    @app.route('/api/shelters/<int:shelter_id>', methods=['PUT'])
    @login_required
    def update_shelter(shelter_id):
        shelter = Shelter.query.get(shelter_id)
        if not shelter:
            return jsonify({'error': 'Shelter not found'}), 404

        data = request.get_json()
        for field in ('name', 'capacity', 'current_occupancy', 'state', 'district', 'shelter_type'):
            if field in data:
                setattr(shelter, field, data[field])
        if 'facilities' in data:
            shelter.facilities = ','.join(data['facilities'])

        db.session.commit()
        return jsonify({'message': 'Shelter updated', 'shelter': shelter.to_dict()})

    @app.route('/api/shelters/<int:shelter_id>', methods=['DELETE'])
    @login_required
    def delete_shelter(shelter_id):
        shelter = Shelter.query.get(shelter_id)
        if not shelter:
            return jsonify({'error': 'Shelter not found'}), 404

        db.session.delete(shelter)
        db.session.commit()
        return jsonify({'message': 'Shelter deleted'})

    @app.route('/api/responders/categories', methods=['GET'])
    def get_responder_categories():
        return jsonify([
            {
                'id': 'medical-hospital',
                'name': 'Hospitals',
                'color': '#b42318',
                'description': 'Emergency treatment, casualty care and ICU support.',
                'shelter_type': 'hospital',
                'priority': 1,
            },
            {
                'id': 'medical-clinic',
                'name': 'Clinics',
                'color': '#b76e00',
                'description': 'Triage, first aid and primary care support.',
                'shelter_type': 'clinic',
                'priority': 2,
            },
            {
                'id': 'responder-fire',
                'name': 'Fire And Rescue Stations',
                'color': '#9a3412',
                'description': 'Fire suppression, rescue and HAZMAT response.',
                'shelter_type': 'fire_station',
                'priority': 3,
            },
            {
                'id': 'responder-police',
                'name': 'Police Stations',
                'color': '#17324d',
                'description': 'Security, evacuation control and traffic management.',
                'shelter_type': 'police_station',
                'priority': 4,
            },
        ])

    @app.route('/api/responders/states', methods=['GET'])
    @login_required
    def get_responder_states():
        category_filter = request.args.get('category', '').strip()
        search_f = request.args.get('search', '').strip()
        counts = _get_classified_responder_counts_by_state(category_filter=category_filter, search_f=search_f)
        return jsonify([{'state': state, 'count': count} for state, count in sorted(counts.items())])

    @app.route('/api/responders/districts', methods=['GET'])
    @login_required
    def get_responder_districts():
        state_filter = request.args.get('state', '').strip()
        category_filter = request.args.get('category', '').strip()
        search_f = request.args.get('search', '').strip()
        counts = _get_classified_responder_counts_by_district(
            state_filter,
            category_filter=category_filter,
            search_f=search_f,
        )
        return jsonify([{'district': district, 'count': count} for district, count in sorted(counts.items())])

    @app.route('/api/responders/types', methods=['GET'])
    @login_required
    def get_responder_types():
        counts = _get_classified_responder_counts_by_type()
        return jsonify([{'type': shelter_type, 'count': count} for shelter_type, count in sorted(counts.items(), key=lambda item: item[1], reverse=True)])

    @app.route('/api/responders/nearest', methods=['GET'])
    @login_required
    def get_nearest_responders():
        try:
            lat = float(request.args.get('lat'))
            lon = float(request.args.get('lon'))
        except (TypeError, ValueError):
            return jsonify({'error': 'lat and lon query parameters are required'}), 400

        limit = min(12, max(1, int(request.args.get('limit', 6))))
        max_distance_km = float(request.args.get('max_distance_km', 50))

        rows = []
        for row in _classified_responder_rows():
            if row.get("latitude") is None or row.get("longitude") is None:
                continue
            try:
                distance = _distance_km(lat, lon, float(row.get("latitude")), float(row.get("longitude")))
            except (TypeError, ValueError):
                continue
            if distance > max_distance_km:
                continue
            item = dict(row)
            item["distance_km"] = round(distance, 2)
            item["navigation_link"] = item.get("navigation_link") or f"https://www.google.com/maps?q={float(item['latitude']):.6f},{float(item['longitude']):.6f}"
            rows.append(item)

        rows.sort(key=lambda item: item["distance_km"])
        return jsonify({
            'incident_location': {'latitude': lat, 'longitude': lon},
            'max_distance_km': max_distance_km,
            'total': len(rows),
            'responders': rows[:limit],
        })

    @app.route('/api/responders', methods=['GET'])
    @login_required
    def get_responders():
        category_filter = request.args.get('category', '').strip()
        state_f = request.args.get('state', '').strip()
        district_f = request.args.get('district', '').strip()
        type_f = request.args.get('type', '').strip()
        search_f = request.args.get('search', '').strip()
        page = max(1, int(request.args.get('page', 1)))
        per_page = min(200, max(1, int(request.args.get('per_page', 50))))

        total, responders = _get_classified_responder_page(
            category_filter=category_filter,
            state_f=state_f,
            district_f=district_f,
            type_f=type_f,
            search_f=search_f,
            page=page,
            per_page=per_page,
        )
        return jsonify({
            'total': total,
            'page': page,
            'per_page': per_page,
            'pages': (total + per_page - 1) // per_page,
            'responders': responders,
        })

    @app.route('/api/responders/summary', methods=['GET'])
    @login_required
    def get_responders_summary():
        rows, counts, states = _get_classified_responder_summary()
        return jsonify({
            'total_responders': len(rows),
            'medical_facilities': counts.get('hospital', 0) + counts.get('clinic', 0),
            'fire_stations': counts.get('fire_station', 0),
            'police_stations': counts.get('police_station', 0),
            'states_covered': len(states),
        })
