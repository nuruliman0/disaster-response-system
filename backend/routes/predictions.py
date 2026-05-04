# routes/predictions.py
import random
from flask import request, jsonify
from ..models.user import db
from ..models.prediction import Prediction
from ..models.incident import Incident
from .auth import login_required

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
            
        # Mocking an ML prediction based on incident severity
        # In a real scenario, this would call a loaded model (e.g. from ml_models directory)
        # using the geographic location and severity.
        
        base_victims = incident.victim_count if incident.victim_count else 5
        
        if incident.severity == 'high':
            predicted_victims = int(base_victims * random.uniform(1.5, 3.0))
            predicted_occupancy = 'overcrowded'
            confidence = round(random.uniform(0.75, 0.95), 2)
            model_type = 'random_forest_industrial_v2'
        elif incident.severity == 'medium':
            predicted_victims = int(base_victims * random.uniform(1.1, 1.5))
            predicted_occupancy = 'near_capacity'
            confidence = round(random.uniform(0.65, 0.85), 2)
            model_type = 'random_forest_industrial_v2'
        else:
            predicted_victims = int(base_victims * random.uniform(0.8, 1.1))
            predicted_occupancy = 'available'
            confidence = round(random.uniform(0.50, 0.70), 2)
            model_type = 'logistic_regression_baseline'
            
        resource_cluster = random.randint(1, 5)
        
        new_prediction = Prediction(
            incident_id=incident.id,
            model_type=model_type,
            predicted_victim_count=predicted_victims,
            predicted_occupancy_level=predicted_occupancy,
            resource_cluster=resource_cluster,
            confidence_score=confidence
        )
        
        db.session.add(new_prediction)
        db.session.commit()
        
        return jsonify({
            'message': 'Prediction generated successfully',
            'incident_type': incident.incident_type,
            'prediction': new_prediction.to_dict()
        }), 201
