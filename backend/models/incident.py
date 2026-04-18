# models/incident.py
from .user import db
from datetime import datetime

class Incident(db.Model):
    __tablename__ = 'incidents'
    
    id = db.Column(db.Integer, primary_key=True)
    incident_type = db.Column(db.String(50), nullable=False)  # explosion, chemical_spill, fire
    location_name = db.Column(db.String(200))
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    severity = db.Column(db.String(20))  # high, medium, low
    victim_count = db.Column(db.Integer, default=0)
    description = db.Column(db.Text)
    reported_at = db.Column(db.DateTime, default=datetime.utcnow)
    resolved_at = db.Column(db.DateTime)
    
    def to_dict(self):
        return {
            'id': self.id,
            'incident_type': self.incident_type,
            'location_name': self.location_name,
            'latitude': self.latitude,
            'longitude': self.longitude,
            'severity': self.severity,
            'victim_count': self.victim_count,
            'description': self.description,
            'reported_at': self.reported_at.isoformat() if self.reported_at else None,
            'resolved_at': self.resolved_at.isoformat() if self.resolved_at else None
        }