# routes/shelters.py
from flask import request, jsonify
from ..models.user import db
from ..models.shelter import Shelter
from .auth import login_required

def register_shelter_routes(app):
    
    @app.route('/api/shelters', methods=['GET'])
    @login_required
    def get_shelters():
        shelters = Shelter.query.all()
        return jsonify([s.to_dict() for s in shelters])
    
    @app.route('/api/shelters/summary', methods=['GET'])
    @login_required
    def get_shelters_summary():
        from ..models.resource import Resource
        shelters = Shelter.query.all()
        total_capacity = sum(s.capacity for s in shelters)
        total_occupancy = sum(s.current_occupancy for s in shelters)
        
        critical_shelters = []
        available_shelters = []
        
        for s in shelters:
            occupancy_rate = (s.current_occupancy / s.capacity) if s.capacity > 0 else 1.0
            if occupancy_rate >= 0.9:
                critical_shelters.append(s.to_dict())
            else:
                available_shelters.append(s.to_dict())
                
        total_resources = Resource.query.count()

        return jsonify({
            'total_shelters': len(shelters),
            'total_capacity': total_capacity,
            'total_occupancy': total_occupancy,
            'availability_percentage': round((1 - (total_occupancy / total_capacity)) * 100, 1) if total_capacity > 0 else 0,
            'total_resources_tracked': total_resources,
            'critical_shelters': critical_shelters,
            'available_shelters': available_shelters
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
        data = request.get_json()
        
        new_shelter = Shelter(
            name=data['name'],
            address=data.get('address', ''),
            latitude=data['latitude'],
            longitude=data['longitude'],
            capacity=data.get('capacity', 0),
            current_occupancy=data.get('current_occupancy', 0),
            facilities=','.join(data.get('facilities', [])),
            contact_phone=data.get('contact_phone', '')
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
        
        if 'name' in data:
            shelter.name = data['name']
        if 'capacity' in data:
            shelter.capacity = data['capacity']
        if 'current_occupancy' in data:
            shelter.current_occupancy = data['current_occupancy']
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