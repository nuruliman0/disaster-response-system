# routes/alerts.py
from flask import request, jsonify
from ..models.user import db
from ..models.alert import Alert
from .auth import login_required
from datetime import datetime

def register_alert_routes(app):
    
    @app.route('/api/alerts', methods=['GET'])
    @login_required
    def get_alerts():
        alerts = Alert.query.order_by(Alert.created_at.desc()).all()
        return jsonify([a.to_dict() for a in alerts])
    
    @app.route('/api/alerts/active', methods=['GET'])
    @login_required
    def get_active_alerts():
        alerts = Alert.query.filter_by(status='active').order_by(Alert.created_at.desc()).all()
        return jsonify([a.to_dict() for a in alerts])
    
    @app.route('/api/alerts', methods=['POST'])
    @login_required
    def create_alert():
        data = request.get_json()
        
        new_alert = Alert(
            alert_type=data['alert_type'],
            location_name=data.get('location_name', ''),
            latitude=data.get('latitude'),
            longitude=data.get('longitude'),
            message=data.get('message', ''),
            victim_density=data.get('victim_density'),
            status='active'
        )
        
        db.session.add(new_alert)
        db.session.commit()
        
        return jsonify({'message': 'Alert created', 'alert': new_alert.to_dict()}), 201
    
    @app.route('/api/alerts/<int:alert_id>/acknowledge', methods=['PUT'])
    @login_required
    def acknowledge_alert(alert_id):
        alert = Alert.query.get(alert_id)
        if not alert:
            return jsonify({'error': 'Alert not found'}), 404
        
        alert.status = 'acknowledged'
        alert.acknowledged_by = request.current_user.get('username')
        alert.acknowledged_at = datetime.utcnow()
        
        db.session.commit()
        return jsonify({'message': 'Alert acknowledged', 'alert': alert.to_dict()})