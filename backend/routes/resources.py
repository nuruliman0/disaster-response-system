# routes/resources.py
from flask import request, jsonify
from ..models.user import db
from ..models.resource import Resource
from ..models.shelter import Shelter
from .auth import login_required

def register_resource_routes(app):
    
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