# models/shelter.py
from .user import db
from datetime import datetime

class Shelter(db.Model):
    __tablename__ = 'shelters'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    address = db.Column(db.String(200))
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    
    # Shelter classification for industrial disasters
    shelter_type = db.Column(db.String(50), nullable=False)  
    # Types: 'hospital', 'clinic', 'fire_station', 'police_station'
    
    category = db.Column(db.String(50), nullable=True)
    # Professional categories: 'Medical - Hospital', 'Medical - Clinic',
    #                         'Coordination - Fire Station', 'Coordination - Police Station'
    
    # Capacity
    capacity = db.Column(db.Integer, default=0)
    current_occupancy = db.Column(db.Integer, default=0)
    
    # Facilities for industrial disaster response
    facilities = db.Column(db.Text)  # Comma-separated: "medical,food,water,security,decontamination,wifi"
    
    # Medical capabilities
    has_hospital_bed = db.Column(db.Boolean, default=False)
    hospital_bed_count = db.Column(db.Integer, default=0)
    has_icu = db.Column(db.Boolean, default=False)
    has_toxicology_lab = db.Column(db.Boolean, default=False)
    has_decontamination_facility = db.Column(db.Boolean, default=False)
    
    # Security & Coordination
    has_security = db.Column(db.Boolean, default=False)
    is_coordination_center = db.Column(db.Boolean, default=False)
    
    # Contact information
    contact_phone = db.Column(db.String(15))
    contact_email = db.Column(db.String(100))
    manager_name = db.Column(db.String(100))
    
    # Geographic context
    state = db.Column(db.String(100))
    district = db.Column(db.String(100))
    source = db.Column(db.String(100), default="Manual Entry")  # "MOH", "OSM", "GoogleMaps", etc.
    source_url = db.Column(db.String(500))
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'address': self.address,
            'latitude': self.latitude,
            'longitude': self.longitude,
            'shelter_type': self.shelter_type,
            'category': self.category,
            'capacity': self.capacity,
            'current_occupancy': self.current_occupancy,
            'available_space': self.capacity - self.current_occupancy,
            'facilities': self.facilities.split(',') if self.facilities else [],
            'has_hospital_bed': self.has_hospital_bed,
            'hospital_bed_count': self.hospital_bed_count,
            'has_icu': self.has_icu,
            'has_toxicology_lab': self.has_toxicology_lab,
            'has_decontamination_facility': self.has_decontamination_facility,
            'has_security': self.has_security,
            'is_coordination_center': self.is_coordination_center,
            'contact_phone': self.contact_phone,
            'contact_email': self.contact_email,
            'manager_name': self.manager_name,
            'state': self.state,
            'district': self.district,
            'source': self.source,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }