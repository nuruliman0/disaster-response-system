# routes/resources.py
from flask import request, jsonify
from ..models.user import db
from ..models.resource import Resource
from ..models.shelter import Shelter
from .auth import login_required
from .shelters import SHELTER_TYPES, _load_shelter_candidates


def _deployable_shelter_query():
    return Shelter.query.filter(Shelter.shelter_type.in_(SHELTER_TYPES))


def _shelter_option_dict(shelter):
    capacity = shelter.capacity or 0
    occupancy = shelter.current_occupancy or 0
    return {
        "id": shelter.id,
        "reference": f"registered:{shelter.id}",
        "name": shelter.name,
        "state": shelter.state or "Not specified",
        "district": shelter.district or "Not specified",
        "shelter_type": shelter.shelter_type,
        "category": shelter.category,
        "capacity": capacity,
        "current_occupancy": occupancy,
        "available_space": max(0, capacity - occupancy),
        "record_scope": "registered",
    }


def _candidate_option_dict(candidate):
    capacity = candidate.get("capacity") or 0
    occupancy = candidate.get("current_occupancy") or 0
    candidate_id = candidate.get("candidate_id") or f"{candidate.get('latitude')},{candidate.get('longitude')}"
    return {
        "id": f"candidate:{candidate_id}",
        "reference": f"candidate:{candidate_id}",
        "candidate_id": candidate_id,
        "name": candidate.get("name") or "Unnamed shelter",
        "state": candidate.get("state") or "Not specified",
        "district": candidate.get("district") or "Not specified",
        "shelter_type": candidate.get("shelter_type") or "public_hall",
        "category": candidate.get("category"),
        "capacity": capacity,
        "current_occupancy": occupancy,
        "available_space": max(0, capacity - occupancy),
        "latitude": candidate.get("latitude"),
        "longitude": candidate.get("longitude"),
        "address": candidate.get("address") or "",
        "record_scope": "candidate",
    }


def _all_deployable_shelter_options():
    registered = [_shelter_option_dict(shelter) for shelter in _deployable_shelter_query().all()]
    candidates = [_candidate_option_dict(candidate) for candidate in _load_shelter_candidates()]
    rows = registered + candidates
    return sorted(rows, key=lambda row: (
        (row.get("state") or "").lower(),
        (row.get("district") or "").lower(),
        (row.get("name") or "").lower(),
    ))


def _filter_option_rows(rows, state="", district="", search=""):
    if state:
        rows = [row for row in rows if (row.get("state") or "").lower() == state.lower()]
    if district:
        rows = [row for row in rows if (row.get("district") or "").lower() == district.lower()]
    if search:
        term = search.lower()
        rows = [
            row for row in rows
            if term in " ".join([
                str(row.get("name") or ""),
                str(row.get("address") or ""),
                str(row.get("state") or ""),
                str(row.get("district") or ""),
                str(row.get("shelter_type") or ""),
            ]).lower()
        ]
    return rows


def _find_candidate_option(candidate_ref):
    if not candidate_ref.startswith("candidate:"):
        return None
    candidate_id = candidate_ref.split("candidate:", 1)[1]
    for candidate in _load_shelter_candidates():
        option = _candidate_option_dict(candidate)
        if str(option.get("candidate_id")) == candidate_id:
            return option
    return None


def _get_or_create_shelter_from_candidate(candidate):
    try:
        latitude = float(candidate.get("latitude"))
        longitude = float(candidate.get("longitude"))
    except (TypeError, ValueError):
        return None

    existing = Shelter.query.filter(
        Shelter.name == candidate.get("name"),
        Shelter.latitude == latitude,
        Shelter.longitude == longitude,
    ).first()
    if existing:
        return existing

    shelter = Shelter(
        name=candidate.get("name") or "Unnamed shelter",
        address=candidate.get("address") or "",
        latitude=latitude,
        longitude=longitude,
        shelter_type=candidate.get("shelter_type") or "public_hall",
        category=candidate.get("category"),
        capacity=int(candidate.get("capacity") or 0),
        current_occupancy=int(candidate.get("current_occupancy") or 0),
        facilities="",
        state=candidate.get("state") or "Not specified",
        district=candidate.get("district") or "Not specified",
        source="OSM Shelter Candidate",
    )
    db.session.add(shelter)
    db.session.flush()
    return shelter


def register_resource_routes(app):

    @app.route('/api/resources/shelters/states', methods=['GET'])
    @login_required
    def get_resource_shelter_states():
        search = request.args.get('search', '').strip()
        rows = _filter_option_rows(_all_deployable_shelter_options(), search=search)
        counts = {}
        for row in rows:
            label = row.get("state") or "Not specified"
            counts[label] = counts.get(label, 0) + 1
        return jsonify([{"state": state, "count": count} for state, count in sorted(counts.items())])

    @app.route('/api/resources/shelters/districts', methods=['GET'])
    @login_required
    def get_resource_shelter_districts():
        state = request.args.get('state', '').strip()
        search = request.args.get('search', '').strip()
        rows = _filter_option_rows(_all_deployable_shelter_options(), state=state, search=search)
        counts = {}
        for row in rows:
            label = row.get("district") or "Not specified"
            counts[label] = counts.get(label, 0) + 1
        return jsonify([{"district": district, "count": count} for district, count in sorted(counts.items())])

    @app.route('/api/resources/shelters', methods=['GET'])
    @login_required
    def get_resource_shelter_options():
        state = request.args.get('state', '').strip()
        district = request.args.get('district', '').strip()
        search = request.args.get('search', '').strip()
        limit = min(500, max(1, int(request.args.get('limit', 200))))
        rows = _filter_option_rows(
            _all_deployable_shelter_options(),
            state=state,
            district=district,
            search=search,
        )
        return jsonify(rows[:limit])
    
    @app.route('/api/resources', methods=['GET'])
    @login_required
    def get_resources():
        resources = Resource.query.all()
        return jsonify([r.to_dict() for r in resources])
    
    @app.route('/api/resources/shelter/<int:shelter_id>', methods=['GET'])
    @login_required
    def get_resources_by_shelter(shelter_id):
        resources = Resource.query.filter_by(shelter_id=shelter_id).all()
        return jsonify([r.to_dict() for r in resources])
    
    @app.route('/api/resources', methods=['POST'])
    @login_required
    def create_resource():
        data = request.get_json(silent=True) or {}
        shelter_ref = str(data.get("shelter_ref") or data.get("shelter_id") or "").strip()

        if shelter_ref.startswith("candidate:"):
            candidate = _find_candidate_option(shelter_ref)
            if not candidate:
                return jsonify({'error': 'Shelter candidate not found'}), 404
            shelter = _get_or_create_shelter_from_candidate(candidate)
            if not shelter:
                return jsonify({'error': 'Shelter candidate has invalid coordinates'}), 400
        else:
            try:
                shelter_id = int(shelter_ref.replace("registered:", ""))
            except (TypeError, ValueError):
                return jsonify({'error': 'A valid shelter selection is required'}), 400
            shelter = Shelter.query.get(shelter_id)

        if not shelter:
            return jsonify({'error': 'Shelter not found'}), 404

        try:
            quantity = int(data.get('quantity', 0))
        except (TypeError, ValueError):
            quantity = 0
        if quantity < 1:
            return jsonify({'error': 'Quantity must be at least 1'}), 400
        
        new_resource = Resource(
            resource_type=data.get('resource_type') or 'medical_kit',
            quantity=quantity,
            shelter_id=shelter.id
        )
        
        db.session.add(new_resource)
        db.session.commit()
        
        return jsonify({'message': 'Resource created', 'resource': new_resource.to_dict()}), 201
    
    @app.route('/api/resources/<int:resource_id>', methods=['PUT'])
    @login_required
    def update_resource(resource_id):
        resource = Resource.query.get(resource_id)
        if not resource:
            return jsonify({'error': 'Resource not found'}), 404
        
        data = request.get_json()
        if 'quantity' in data:
            resource.quantity = data['quantity']
        if 'shelter_id' in data:
            resource.shelter_id = data['shelter_id']
        
        db.session.commit()
        return jsonify({'message': 'Resource updated', 'resource': resource.to_dict()})
    
    @app.route('/api/resources/<int:resource_id>', methods=['DELETE'])
    @login_required
    def delete_resource(resource_id):
        resource = Resource.query.get(resource_id)
        if not resource:
            return jsonify({'error': 'Resource not found'}), 404
        
        db.session.delete(resource)
        db.session.commit()
        return jsonify({'message': 'Resource deleted'})
