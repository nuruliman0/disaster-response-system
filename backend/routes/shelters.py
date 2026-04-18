# routes/shelters.py
from flask import request, jsonify
from ..models.user import db
from ..models.shelter import Shelter
import jwt
from ..config import Config

def verify_token(token):
    try:
        return jwt.decode(token, Config.SECRET_KEY, algorithms=['HS256'])
    except:
        return None

def get_token_from_header(request):
    auth = request.headers.get('Authorization', '')
    return auth.replace('Bearer ', '')

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        token = get_token_from_header(request)
        if not token:
            return jsonify({'error': 'Token required'}), 401
        payload = verify_token(token)
        if not payload:
            return jsonify({'error': 'Invalid or expired token'}), 401
        request.current_user = payload
        return f(*args, **kwargs)
    return decorated

def register_shelter_routes(app):
    
    @app.route('/api/shelters', methods=['GET'])
    @login_required
    def get_shelters():
        shelters = Shelter.query.all()
        return jsonify([s.to_dict() for s in shelters])
    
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