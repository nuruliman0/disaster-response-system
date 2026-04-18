# models/resource.py
from .user import db
from datetime import datetime

class Resource(db.Model):
    __tablename__ = 'resources'
    
    id = db.Column(db.Integer, primary_key=True)
    resource_type = db.Column(db.String(50), nullable=False)  # medical_kit, vehicle, personnel, food, water
    quantity = db.Column(db.Integer, default=0)
    shelter_id = db.Column(db.Integer, db.ForeignKey('shelters.id'))
    last_updated = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'resource_type': self.resource_type,
            'quantity': self.quantity,
            'shelter_id': self.shelter_id,
            'last_updated': self.last_updated.isoformat() if self.last_updated else None
        }