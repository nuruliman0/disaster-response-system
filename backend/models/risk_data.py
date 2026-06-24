# models/risk_data.py
from datetime import date, datetime

from .user import db


class IndustrialZone(db.Model):
    __tablename__ = "industrial_zones"

    id = db.Column(db.Integer, primary_key=True)
    place = db.Column(db.String(120), nullable=False)
    place_key = db.Column(db.String(120), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    area_km2 = db.Column(db.Float, default=0)
    risk_score = db.Column(db.Float, default=0)
    risk_level = db.Column(db.String(20), default="Low")
    historical_incident_count = db.Column(db.Integer, default=0)
    source = db.Column(db.String(80), default="OpenStreetMap")
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint("place_key", "name", name="uq_industrial_zone_place_name"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "place": self.place,
            "place_key": self.place_key,
            "name": self.name,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "area_km2": self.area_km2,
            "risk_score": self.risk_score,
            "risk_level": self.risk_level,
            "historical_incident_count": self.historical_incident_count,
            "source": self.source,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class HistoricalIncident(db.Model):
    __tablename__ = "historical_incidents"

    id = db.Column(db.Integer, primary_key=True)
    incident_type = db.Column(db.String(50), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    location_name = db.Column(db.String(200))
    state = db.Column(db.String(100), index=True)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    severity = db.Column(db.String(20), default="medium")
    casualty_count = db.Column(db.Integer, default=0)
    incident_date = db.Column(db.Date, default=date.today)
    source_name = db.Column(db.String(120), default="Simulated prototype dataset")
    source_url = db.Column(db.String(500))
    is_simulated = db.Column(db.Boolean, default=True)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "incident_type": self.incident_type,
            "title": self.title,
            "location_name": self.location_name,
            "state": self.state,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "severity": self.severity,
            "casualty_count": self.casualty_count,
            "incident_date": self.incident_date.isoformat() if self.incident_date else None,
            "source_name": self.source_name,
            "source_url": self.source_url,
            "is_simulated": self.is_simulated,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class PopulationLayer(db.Model):
    __tablename__ = "population_layers"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    source = db.Column(db.String(120), nullable=False)
    geography = db.Column(db.String(120), nullable=False, index=True)
    year = db.Column(db.Integer, nullable=False)
    population_count = db.Column(db.Integer)
    population_density_per_km2 = db.Column(db.Float)
    resolution = db.Column(db.String(80))
    source_url = db.Column(db.String(500))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint("source", "geography", "year", name="uq_population_layer_source_geography_year"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "source": self.source,
            "geography": self.geography,
            "year": self.year,
            "population_count": self.population_count,
            "population_density_per_km2": self.population_density_per_km2,
            "resolution": self.resolution,
            "source_url": self.source_url,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
