# routes/predictions.py
import math
from flask import request, jsonify
from ..models.user import db
from ..models.prediction import Prediction
from ..models.incident import Incident
from ..models.shelter import Shelter
from ..models.risk_data import PopulationLayer
from ..utils.occupancy_predictor import predict_shelter_occupancy_simple
from .auth import login_required
from .shelters import SHELTER_TYPES, _load_shelter_candidates
from .resources import _find_candidate_option, _get_or_create_shelter_from_candidate

# ML model inference (loaded lazily on first request)
try:
    from ..ml_models.shelter_ml import score_shelter_suitability, predict_occupancy, predict_victim_density
    ML_MODELS_AVAILABLE = True
except Exception as _ml_err:
    ML_MODELS_AVAILABLE = False
    _ML_ERR = str(_ml_err)



SEVERITY_FACTORS = {
    "low": 0.65,
    "medium": 1.0,
    "high": 1.55,
}

INCIDENT_PROFILES = {
    "chemical_spill": {"radius_km": 3.0, "impact_rate": 0.006, "model": "exposure_radius_chemical_v1"},
    "chemical_leak": {"radius_km": 5.0, "impact_rate": 0.008, "model": "exposure_radius_chemical_v1"},
    "toxic_gas": {"radius_km": 7.0, "impact_rate": 0.010, "model": "exposure_radius_plume_v1"},
    "explosion": {"radius_km": 2.0, "impact_rate": 0.012, "model": "exposure_radius_explosion_v1"},
    "fire": {"radius_km": 1.5, "impact_rate": 0.007, "model": "exposure_radius_fire_v1"},
    "equipment_failure": {"radius_km": 1.0, "impact_rate": 0.003, "model": "exposure_radius_equipment_v1"},
}

STATE_DENSITY_PER_KM2 = {
    "kuala lumpur": 8600,
    "putrajaya": 2300,
    "selangor": 1000,
    "pulau pinang": 1700,
    "melaka": 580,
    "johor": 210,
    "perak": 130,
    "kedah": 200,
    "negeri sembilan": 230,
    "pahang": 45,
    "terengganu": 95,
    "kelantan": 110,
    "perlis": 310,
    "sabah": 55,
    "sarawak": 25,
    "labuan": 950,
}


def get_incident_profile(incident_type):
    key = (incident_type or "").lower()
    return INCIDENT_PROFILES.get(key, {
        "radius_km": 2.0,
        "impact_rate": 0.005,
        "model": "exposure_radius_general_v1",
    })


def estimate_population_density(location_name):
    normalized = (location_name or "").lower()
    layers = PopulationLayer.query.order_by(PopulationLayer.year.desc()).all()
    for layer in layers:
        geography = (layer.geography or "").lower()
        if geography and geography in normalized and layer.population_density_per_km2:
            return layer.population_density_per_km2, f"{layer.source} population layer: {layer.geography} {layer.year}"

    for state_name, density in STATE_DENSITY_PER_KM2.items():
        if state_name in normalized:
            return density, f"state-level density fallback matched from location text: {state_name}"
    return 350, "national density fallback; replace with WorldPop or DOSM district population layer"


def estimate_occupancy_level(predicted_victims):
    if predicted_victims >= 250:
        return "overcrowded"
    if predicted_victims >= 80:
        return "near_capacity"
    return "available"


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


def calculate_victim_prediction(incident, payload):
    profile = get_incident_profile(incident.incident_type)
    radius_km = float(payload.get("radius_km") or profile["radius_km"])

    if payload.get("population_density_per_km2"):
        density_per_km2 = float(payload["population_density_per_km2"])
        density_source = "request override"
    else:
        density_per_km2, density_source = estimate_population_density(incident.location_name)

    severity_factor = SEVERITY_FACTORS.get((incident.severity or "").lower(), 1.0)
    exposed_area_km2 = math.pi * radius_km * radius_km
    estimated_population_in_radius = int(round(exposed_area_km2 * density_per_km2))
    predicted_victims = max(0, int(round(
        estimated_population_in_radius * profile["impact_rate"] * severity_factor
    )))

    if incident.victim_count:
        predicted_victims = max(predicted_victims, int(incident.victim_count))

    exposure_ratio = min(1, estimated_population_in_radius / 50_000)
    risk_score = round(min(95, (severity_factor * 28) + (exposure_ratio * 42) + (profile["impact_rate"] * 900)), 1)
    confidence = 0.78 if payload.get("population_density_per_km2") else 0.62

    return {
        "model_type": profile["model"],
        "predicted_victims": predicted_victims,
        "predicted_occupancy": estimate_occupancy_level(predicted_victims),
        "resource_cluster": 3 if risk_score > 70 else 2 if risk_score >= 40 else 1,
        "confidence": confidence,
        "calculation": {
            "radius_km": radius_km,
            "exposed_area_km2": round(exposed_area_km2, 2),
            "population_density_per_km2": density_per_km2,
            "population_density_source": density_source,
            "estimated_population_in_radius": estimated_population_in_radius,
            "incident_impact_rate": profile["impact_rate"],
            "severity_factor": severity_factor,
            "risk_score": risk_score,
            "risk_level": "High" if risk_score > 70 else "Medium" if risk_score >= 40 else "Low",
            "formula": "predicted_victims = pi * radius_km^2 * population_density_per_km2 * incident_impact_rate * severity_factor",
            "confidence_basis": (
                "Higher confidence when incident-specific or verified district population density is supplied; "
                "lower confidence when state/national fallback density is used."
            ),
        }
    }


def register_prediction_routes(app):

    @app.route('/api/predictions', methods=['GET'])
    @login_required
    def get_predictions():
        predictions = Prediction.query.order_by(Prediction.created_at.desc()).all()
        return jsonify([p.to_dict() for p in predictions])

    @app.route('/api/predictions/predict/<int:incident_id>', methods=['POST'])
    @login_required
    def run_prediction(incident_id):
        incident = Incident.query.get(incident_id)
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404

        payload = request.get_json(silent=True) or {}
        prediction = calculate_victim_prediction(incident, payload)
        
        new_prediction = Prediction(
            incident_id=incident.id,
            model_type=prediction["model_type"],
            predicted_victim_count=prediction["predicted_victims"],
            predicted_occupancy_level=prediction["predicted_occupancy"],
            resource_cluster=prediction["resource_cluster"],
            confidence_score=prediction["confidence"]
        )
        
        db.session.add(new_prediction)
        db.session.commit()
        
        return jsonify({
            'message': 'Prediction generated successfully',
            'incident_type': incident.incident_type,
            'prediction': {
                **new_prediction.to_dict(),
                'calculation': prediction["calculation"],
            }
        }), 201
    
    @app.route('/api/shelters/recommendations/<int:incident_id>', methods=['GET'])
    @login_required
    def recommend_shelters(incident_id):
        """
        Recommend suitable shelters for an incident based on occupancy prediction.
        
        Returns shelters ranked by suitability with predicted occupancy.
        """
        incident = Incident.query.get(incident_id)
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404
        
        # Get the latest prediction for this incident
        prediction = Prediction.query.filter_by(incident_id=incident_id).order_by(
            Prediction.created_at.desc()
        ).first()
        
        if not prediction:
            return jsonify({'error': 'No prediction found for this incident. Run prediction first.'}), 400
        
        predicted_victims = prediction.predicted_victim_count
        
        # Use evacuation shelters only. Emergency responders are listed separately.
        shelters_db = Shelter.query.filter(Shelter.shelter_type.in_(SHELTER_TYPES)).all()
        shelters_list = []
        for shelter in shelters_db:
            row = shelter.to_dict()
            row["shelter_ref"] = f"registered:{shelter.id}"
            row["record_scope"] = "registered"
            shelters_list.append(row)
        shelters_list += _load_shelter_candidates()
        
        if not shelters_list:
            return jsonify({'error': 'No evacuation shelter records available'}), 400
        
        # Predict occupancy for each shelter
        occupancy_predictions = predict_shelter_occupancy_simple(
            incident_location=(float(incident.latitude), float(incident.longitude)),
            predicted_victims=predicted_victims,
            incident_type=incident.incident_type,
            incident_severity=incident.severity,
            shelters=shelters_list
        )
        
        # Calculate priority score for each shelter
        recommendations = []
        for occ in occupancy_predictions:
            # Priority factors:
            # 1. Not over capacity (very important)
            # 2. Close distance (important)
            # 3. Suitable shelter category
            # 4. Enough space for new arrivals
            
            is_overcapacity = occ['is_over_capacity']
            distance = occ['distance_km']
            available_space = occ['available_space']
            occupancy_pct = occ['occupancy_percentage']
            
            # Calculate score (0-100)
            if is_overcapacity:
                priority_score = 10  # Very low priority
            elif occupancy_pct > 90:
                priority_score = 30  # Low priority
            elif distance > 15:
                priority_score = 40  # Medium-low (too far)
            elif occupancy_pct > 75:
                priority_score = 60  # Medium priority
            elif occupancy_pct > 50:
                priority_score = 75  # Good
            else:
                priority_score = 90  # Excellent capacity
            
            # Bonus for proximity (within 5km)
            if distance < 5:
                priority_score += 10
            
            # Bonus for high-capacity evacuation shelters
            if occ['shelter_type'] in ['stadium', 'university']:
                priority_score += 15
            
            # Cap score at 100
            priority_score = min(100, priority_score)
            
            recommendations.append({
                'shelter_id': occ['shelter_id'],
                'shelter_ref': occ.get('shelter_ref'),
                'record_scope': occ.get('record_scope'),
                'shelter_name': occ['shelter_name'],
                'shelter_type': occ['shelter_type'],
                'priority_score': priority_score,
                'recommendation_reason': _get_recommendation_reason(occ, priority_score),
                'distance_km': occ['distance_km'],
                'current_occupancy': occ['current_occupancy'],
                'predicted_occupancy': occ['predicted_occupancy'],
                'capacity': occ['capacity'],
                'available_space': occ['available_space'],
                'occupancy_percentage': occ['occupancy_percentage'],
                'predicted_new_arrivals': occ['predicted_new_arrivals'],
                'is_over_capacity': occ['is_over_capacity'],
            })
        
        # Sort by priority score (highest first)
        recommendations.sort(key=lambda x: x['priority_score'], reverse=True)
        
        return jsonify({
            'incident_id': incident_id,
            'incident_location': {
                'latitude': incident.latitude,
                'longitude': incident.longitude,
                'name': incident.location_name
            },
            'incident_type': incident.incident_type,
            'incident_severity': incident.severity,
            'predicted_victims': predicted_victims,
            'total_shelter_capacity': sum(s['capacity'] for s in shelters_list),
            'recommendations': recommendations,
            'summary': {
                'primary_shelter': recommendations[0]['shelter_name'] if recommendations else None,
                'primary_shelter_priority': recommendations[0]['priority_score'] if recommendations else None,
                'can_accommodate_all': sum(s['available_space'] for s in recommendations) >= predicted_victims,
                'shelters_within_10km': len([r for r in recommendations if r['distance_km'] <= 10]),
            }
        }), 200

    @app.route('/api/predictions/incidents/<int:incident_id>/shelter-occupancy', methods=['POST'])
    @login_required
    def update_recommended_shelter_occupancy(incident_id):
        incident = Incident.query.get(incident_id)
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404

        data = request.get_json(silent=True) or {}
        shelter_ref = str(data.get('shelter_ref') or data.get('shelter_id') or '').strip()
        if not shelter_ref:
            return jsonify({'error': 'A shelter reference is required'}), 400

        try:
            evacuees_sent = int(data.get('evacuees_sent', 0))
        except (TypeError, ValueError):
            evacuees_sent = 0
        if evacuees_sent < 1:
            return jsonify({'error': 'Evacuees sent must be at least 1'}), 400

        if shelter_ref.startswith('candidate:'):
            candidate = _find_candidate_option(shelter_ref)
            if not candidate:
                return jsonify({'error': 'Shelter candidate not found'}), 404
            shelter = _get_or_create_shelter_from_candidate(candidate)
            if not shelter:
                return jsonify({'error': 'Shelter candidate has invalid coordinates'}), 400
        else:
            try:
                shelter_id = int(shelter_ref.replace('registered:', ''))
            except (TypeError, ValueError):
                return jsonify({'error': 'A valid shelter reference is required'}), 400
            shelter = Shelter.query.get(shelter_id)

        if not shelter:
            return jsonify({'error': 'Shelter not found'}), 404

        previous_occupancy = shelter.current_occupancy or 0
        shelter.current_occupancy = max(0, previous_occupancy + evacuees_sent)
        db.session.commit()

        return jsonify({
            'message': 'Shelter occupancy updated',
            'incident_id': incident.id,
            'incident_location': incident.location_name,
            'shelter': shelter.to_dict(),
            'previous_occupancy': previous_occupancy,
            'evacuees_sent': evacuees_sent,
            'current_occupancy': shelter.current_occupancy,
            'capacity': shelter.capacity,
            'occupancy_rate_percent': round((shelter.current_occupancy / shelter.capacity) * 100, 1) if shelter.capacity else 0,
            'is_over_capacity': bool(shelter.capacity and shelter.current_occupancy > shelter.capacity),
        }), 200

    # Register ML-powered routes
    _register_ml_routes(app)

def _get_recommendation_reason(occupancy_pred, priority_score):
    """Generate human-readable recommendation reason."""
    if occupancy_pred['is_over_capacity']:
        return "Over capacity - not recommended"
    if occupancy_pred['occupancy_percentage'] > 90:
        return "Very full - use as last resort"
    if occupancy_pred['distance_km'] > 15:
        return "Distant but has capacity"
    if occupancy_pred['shelter_type'] in ['stadium', 'university']:
        return "Large-scale evacuation shelter with strong capacity"
    if occupancy_pred['shelter_type'] in ['public_hall', 'community_center', 'community_centre']:
        return "Primary public shelter near the incident area"
    if occupancy_pred['shelter_type'] == 'school':
        return "Secondary shelter with available space"
    if occupancy_pred['shelter_type'] in ['stadium', 'community_center']:
        return "Mass accommodation - good for evacuation"
    return "Alternative shelter with available space"


def _register_ml_routes(app):
    """Register ML-powered prediction endpoints."""

    @app.route('/api/predictions/model-status', methods=['GET'])
    @login_required
    def model_status():
        """Check if trained ML models are loaded and ready."""
        if not ML_MODELS_AVAILABLE:
            return jsonify({
                'available': False,
                'error': _ML_ERR if '_ML_ERR' in dir() else 'Models not loaded',
                'hint': 'Run: python -m backend.ml_models.train_shelter_model'
            }), 503

        try:
            import json
            from pathlib import Path
            report_path = Path(__file__).resolve().parents[1] / 'ml_models' / 'training_report.json'
            report = json.loads(report_path.read_text()) if report_path.exists() else {}
            return jsonify({
                'available': True,
                'models': ['random_forest', 'logistic_regression', 'kmeans'],
                'training_summary': {
                    'dataset_size':        report.get('dataset', {}).get('total_records'),
                    'rf_r2':               report.get('random_forest', {}).get('r2'),
                    'lr_accuracy':         report.get('logistic_regression', {}).get('accuracy'),
                    'lr_f1_macro':         report.get('logistic_regression', {}).get('f1_macro'),
                    'kmeans_silhouette':   report.get('kmeans', {}).get('silhouette_score'),
                    'kmeans_n_clusters':   report.get('kmeans', {}).get('n_clusters'),
                },
                'label_distribution': report.get('dataset', {}).get('label_distribution', {}),
            })
        except Exception as exc:
            return jsonify({'available': True, 'error': str(exc)}), 200

    @app.route('/api/predictions/shelter-suitability', methods=['POST'])
    @login_required
    def shelter_suitability():
        """
        ML-powered shelter suitability prediction.

        Request body:
        {
            "lat": 3.1390,
            "lon": 101.6869,
            "incident_type": "chemical_spill",
            "severity": "high",
            "radius_km": 3.0,          # optional
            "max_distance_km": 30,     # optional, default 30
            "top_n": 10                # optional, default 10
        }

        Returns shelters ranked by ML suitability score.
        """
        if not ML_MODELS_AVAILABLE:
            return jsonify({
                'error': 'ML models not available',
                'hint': 'Run: python -m backend.ml_models.train_shelter_model'
            }), 503

        body = request.get_json(silent=True) or {}
        lat  = body.get('lat')
        lon  = body.get('lon')

        if lat is None or lon is None:
            return jsonify({'error': 'lat and lon are required'}), 400

        try:
            lat = float(lat)
            lon = float(lon)
        except (TypeError, ValueError):
            return jsonify({'error': 'lat and lon must be numeric'}), 400

        incident_type   = body.get('incident_type', 'general')
        severity        = body.get('severity', 'medium')
        max_dist        = float(body.get('max_distance_km', 30))
        top_n           = int(body.get('top_n', 10))

        incident_payload = {
            'lat': lat, 'lon': lon,
            'incident_type': incident_type,
            'severity': severity,
        }

        shelters_db = Shelter.query.filter(Shelter.shelter_type.in_(SHELTER_TYPES)).all()
        shelter_rows = []
        for shelter in shelters_db:
            row = shelter.to_dict()
            row["id"] = shelter.id
            row["record_scope"] = "registered"
            shelter_rows.append(row)
        shelter_rows.extend(_load_shelter_candidates())

        if not shelter_rows:
            return jsonify({'error': 'No shelter records available. Load or verify shelter data first.'}), 400

        nearby_rows = []
        for row in shelter_rows:
            if row.get("latitude") is None or row.get("longitude") is None:
                continue
            try:
                distance_km = haversine_km(lat, lon, float(row.get("latitude")), float(row.get("longitude")))
            except (TypeError, ValueError):
                continue
            if distance_km <= max_dist:
                row["_distance_km"] = distance_km
                nearby_rows.append(row)

        nearby_rows = sorted(nearby_rows, key=lambda item: item.get("_distance_km", 999999))[:300]

        results = []
        for row in nearby_rows:
            shelter_dict = {
                **row,
                'lat': float(row.get("latitude")),
                'lon': float(row.get("longitude")),
                'shelter_category': row.get("shelter_type", "unknown"),
            }
            try:
                scored = score_shelter_suitability(shelter_dict, incident_payload)
                if scored['distance_km'] <= max_dist:
                    results.append({
                        'shelter_id':        row.get("id"),
                        'shelter_ref':       f"registered:{row.get('id')}" if row.get("id") else f"candidate:{row.get('candidate_id')}",
                        'shelter_name':      row.get("name"),
                        'shelter_type':      row.get("shelter_type", ""),
                        'record_scope':      row.get("record_scope", "candidate"),
                        'address':           row.get("address", ""),
                        'lat':               float(row.get("latitude")),
                        'lon':               float(row.get("longitude")),
                        'capacity':          row.get("capacity"),
                        'current_occupancy': row.get("current_occupancy", 0),
                        **scored,
                    })
            except Exception as exc:
                continue  # skip shelters with missing data

        # Sort by suitability score descending
        results.sort(key=lambda x: x['suitability_score'], reverse=True)
        top_results = results[:top_n]

        return jsonify({
            'incident': {
                'lat': lat, 'lon': lon,
                'type': incident_type,
                'severity': severity,
            },
            'ml_models_used': ['random_forest', 'logistic_regression', 'kmeans'],
            'total_shelters_evaluated': len(results),
            'top_n': top_n,
            'recommendations': top_results,
            'summary': {
                'best_shelter':       top_results[0]['shelter_name'] if top_results else None,
                'best_score':         top_results[0]['suitability_score'] if top_results else None,
                'available_count':    sum(1 for r in results
                                         if r.get('ml_predictions', {})
                                         .get('occupancy', {})
                                         .get('occupancy_level') == 'Available'),
                'within_10km_count':  sum(1 for r in results if r['distance_km'] <= 10),
            }
        }), 200
