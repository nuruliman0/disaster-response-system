# routes/incidents.py
from flask import request, jsonify
from ..models.user import db
from ..models.incident import Incident
from ..models.alert import Alert
from ..models.prediction import Prediction
from datetime import datetime
from .auth import login_required
from .alerts import send_alert_for_alert

def register_incident_routes(app):
    
    @app.route('/api/incidents', methods=['GET'])
    @login_required
    def get_incidents():
        incidents = Incident.query.order_by(Incident.reported_at.desc()).all()
        return jsonify([i.to_dict() for i in incidents])
    
    @app.route('/api/incidents/<int:incident_id>', methods=['GET'])
    @login_required
    def get_incident(incident_id):
        incident = Incident.query.get(incident_id)
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404
        return jsonify(incident.to_dict())
    
    @app.route('/api/incidents', methods=['POST'])
    @login_required
    def create_incident():
        data = request.get_json()
        
        new_incident = Incident(
            incident_type=data['incident_type'],
            location_name=data.get('location_name', ''),
            latitude=data.get('latitude'),
            longitude=data.get('longitude'),
            severity=data.get('severity', 'medium'),
            victim_count=data.get('victim_count', 0),
            description=data.get('description', '')
        )
        
        db.session.add(new_incident)
        
        # Auto-trigger alert based on incident severity. Large victim counts escalate the alert.
        alert_type = 'high' if new_incident.victim_count > 10 else new_incident.severity
        incident_label = new_incident.incident_type.replace('_', ' ')
        message = (
            f"{new_incident.severity.capitalize()} severity {incident_label} reported. "
            f"Victim count recorded: {new_incident.victim_count}. "
            f"Summary: {new_incident.description or 'No additional field summary provided.'}"
        )
        
        new_alert = Alert(
            alert_type=alert_type,
            location_name=new_incident.location_name,
            latitude=new_incident.latitude,
            longitude=new_incident.longitude,
            message=message,
            victim_density=float(new_incident.victim_count) / 100.0 if new_incident.victim_count else 0.1,
            status='active'
        )
        db.session.add(new_alert)
        
        db.session.commit()

        alert_delivery = send_alert_for_alert(new_alert)
        
        return jsonify({
            'message': 'Incident logged',
            'incident': new_incident.to_dict(),
            'alert': new_alert.to_dict(),
            'alert_delivery': alert_delivery,
        }), 201
    
    @app.route('/api/incidents/<int:incident_id>', methods=['PUT'])
    @login_required
    def update_incident(incident_id):
        incident = Incident.query.get(incident_id)
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404
        
        data = request.get_json()
        if 'victim_count' in data:
            incident.victim_count = data['victim_count']
        if 'severity' in data:
            incident.severity = data['severity']
        if 'resolved_at' in data:
            incident.resolved_at = data['resolved_at']
            if incident.resolved_at:
                # Auto-resolve active alerts for this location
                active_alerts = Alert.query.filter_by(location_name=incident.location_name, status='active').all()
                for alert in active_alerts:
                    alert.status = 'resolved'
                    alert.acknowledged_by = 'system_auto'
                    alert.acknowledged_at = datetime.utcnow()
        
        db.session.commit()
        return jsonify({'message': 'Incident updated', 'incident': incident.to_dict()})

    @app.route('/api/incidents/<int:incident_id>', methods=['DELETE'])
    @login_required
    def delete_incident(incident_id):
        incident = Incident.query.get(incident_id)
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404

        deleted_predictions = Prediction.query.filter_by(incident_id=incident.id).delete()
        related_alerts_query = Alert.query.filter_by(location_name=incident.location_name)
        if incident.latitude is not None and incident.longitude is not None:
            related_alerts_query = related_alerts_query.filter_by(
                latitude=incident.latitude,
                longitude=incident.longitude,
            )
        deleted_alerts = related_alerts_query.delete()

        db.session.delete(incident)
        db.session.commit()

        return jsonify({
            'message': 'Incident deleted',
            'incident_id': incident_id,
            'deleted_predictions': deleted_predictions,
            'deleted_alerts': deleted_alerts,
        })
