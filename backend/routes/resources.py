# routes/resources.py
from flask import request, jsonify
from sqlalchemy import func, or_
from ..models.user import db
from ..models.resource import Resource
from ..models.shelter import Shelter
from .auth import login_required
from .shelters import SHELTER_TYPES


def _deployable_shelter_query():
    return Shelter.query.filter(Shelter.shelter_type.in_(SHELTER_TYPES))


def _apply_shelter_option_filters(query, state="", district="", search=""):
    if state:
        query = query.filter(Shelter.state.ilike(state))
    if district:
        query = query.filter(Shelter.district.ilike(district))
    if search:
        term = f"%{search}%"
        query = query.filter(
            or_(
                Shelter.name.ilike(term),
                Shelter.address.ilike(term),
                Shelter.state.ilike(term),
                Shelter.district.ilike(term),
            )
        )
    return query


def _shelter_option_dict(shelter):
    capacity = shelter.capacity or 0
    occupancy = shelter.current_occupancy or 0
    return {
        "id": shelter.id,
        "name": shelter.name,
        "state": shelter.state or "Not specified",
        "district": shelter.district or "Not specified",
        "shelter_type": shelter.shelter_type,
        "category": shelter.category,
        "capacity": capacity,
        "current_occupancy": occupancy,
        "available_space": max(0, capacity - occupancy),
    }

def register_resource_routes(app):

    @app.route('/api/resources/shelters/states', methods=['GET'])
    @login_required
    def get_resource_shelter_states():
        search = request.args.get('search', '').strip()
        query = _apply_shelter_option_filters(_deployable_shelter_query(), search=search)
        counts = {}
        for state_name, count in (
            query.with_entities(Shelter.state, func.count(Shelter.id))
            .group_by(Shelter.state)
            .all()
        ):
            label = state_name or "Not specified"
            counts[label] = counts.get(label, 0) + count
        return jsonify([{"state": state, "count": count} for state, count in sorted(counts.items())])

    @app.route('/api/resources/shelters/districts', methods=['GET'])
    @login_required
    def get_resource_shelter_districts():
        state = request.args.get('state', '').strip()
        search = request.args.get('search', '').strip()
        query = _apply_shelter_option_filters(_deployable_shelter_query(), state=state, search=search)
        counts = {}
        for district_name, count in (
            query.with_entities(Shelter.district, func.count(Shelter.id))
            .group_by(Shelter.district)
            .all()
        ):
            label = district_name or "Not specified"
            counts[label] = counts.get(label, 0) + count
        return jsonify([{"district": district, "count": count} for district, count in sorted(counts.items())])

    @app.route('/api/resources/shelters', methods=['GET'])
    @login_required
    def get_resource_shelter_options():
        state = request.args.get('state', '').strip()
        district = request.args.get('district', '').strip()
        search = request.args.get('search', '').strip()
        limit = min(500, max(1, int(request.args.get('limit', 200))))
        query = _apply_shelter_option_filters(
            _deployable_shelter_query(),
            state=state,
            district=district,
            search=search,
        )
        shelters = query.order_by(Shelter.state.asc(), Shelter.district.asc(), Shelter.name.asc()).limit(limit).all()
        return jsonify([_shelter_option_dict(shelter) for shelter in shelters])
    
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
        data = request.get_json()
        
        shelter = Shelter.query.get(data['shelter_id'])
        if not shelter:
            return jsonify({'error': 'Shelter not found'}), 404
        
        new_resource = Resource(
            resource_type=data['resource_type'],
            quantity=data['quantity'],
            shelter_id=data['shelter_id']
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
