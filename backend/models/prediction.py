# models/prediction.py
from .user import db
from datetime import datetime

class Prediction(db.Model):
    __tablename__ = 'predictions'
    
    id = db.Column(db.Integer, primary_key=True)
    incident_id = db.Column(db.Integer, db.ForeignKey('incidents.id'))
    model_type = db.Column(db.String(50))  # random_forest, logistic_regression, kmeans
    predicted_victim_count = db.Column(db.Integer)
    predicted_occupancy_level = db.Column(db.String(20))  # available, near_capacity, overcrowded
    resource_cluster = db.Column(db.Integer)
    confidence_score = db.Column(db.Float)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'incident_id': self.incident_id,
            'model_type': self.model_type,
            'predicted_victim_count': self.predicted_victim_count,
            'predicted_occupancy_level': self.predicted_occupancy_level,
            'resource_cluster': self.resource_cluster,
            'confidence_score': self.confidence_score,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }