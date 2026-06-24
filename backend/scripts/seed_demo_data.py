from datetime import datetime, timedelta
from backend.app import app
from backend.models.user import db, User
from backend.models.shelter import Shelter
from backend.models.resource import Resource
from backend.models.incident import Incident
from backend.models.alert import Alert
from backend.models.prediction import Prediction
from backend.models.risk_data import HistoricalIncident, IndustrialZone, PopulationLayer


def ensure_user(username, full_name, staff_id, phone_number, role, password):
    user = User.query.filter_by(username=username).first()
    if user is None:
        user = User.query.filter_by(staff_id=staff_id).first()
    if user is None:
        user = User(
            username=username,
            full_name=full_name,
            staff_id=staff_id,
            phone_number=phone_number,
            role=role,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        return user

    user.username = username
    user.full_name = full_name
    user.staff_id = staff_id
    user.phone_number = phone_number
    user.role = role
    if not user.password_hash:
        user.set_password(password)
    db.session.flush()
    return user


def ensure_shelter(data):
    shelter = Shelter.query.filter_by(name=data["name"]).first()
    if shelter is None:
        shelter = Shelter(**data)
        db.session.add(shelter)
        db.session.flush()
        return shelter

    for key, value in data.items():
        setattr(shelter, key, value)
    db.session.flush()
    return shelter


def ensure_resource(resource_type, shelter_id, quantity):
    resource = Resource.query.filter_by(resource_type=resource_type, shelter_id=shelter_id).first()
    if resource is None:
        resource = Resource(resource_type=resource_type, shelter_id=shelter_id, quantity=quantity)
        db.session.add(resource)
        db.session.flush()
        return resource

    resource.quantity = quantity
    db.session.flush()
    return resource


def ensure_incident(data):
    incident = Incident.query.filter_by(location_name=data["location_name"], incident_type=data["incident_type"]).first()
    if incident is None:
        incident = Incident(**data)
        db.session.add(incident)
        db.session.flush()
        return incident

    for key, value in data.items():
        setattr(incident, key, value)
    db.session.flush()
    return incident


def ensure_alert(data):
    alert = Alert.query.filter_by(location_name=data["location_name"], alert_type=data["alert_type"]).first()
    if alert is None:
        alert = Alert(**data)
        db.session.add(alert)
        db.session.flush()
        return alert

    for key, value in data.items():
        setattr(alert, key, value)
    db.session.flush()
    return alert


def ensure_prediction(data):
    prediction = Prediction.query.filter_by(incident_id=data["incident_id"], model_type=data["model_type"]).first()
    if prediction is None:
        prediction = Prediction(**data)
        db.session.add(prediction)
        db.session.flush()
        return prediction

    for key, value in data.items():
        setattr(prediction, key, value)
    db.session.flush()
    return prediction


def ensure_historical_incident(data):
    incident = HistoricalIncident.query.filter_by(title=data["title"]).first()
    if incident is None:
        incident = HistoricalIncident(**data)
        db.session.add(incident)
        db.session.flush()
        return incident

    for key, value in data.items():
        setattr(incident, key, value)
    db.session.flush()
    return incident


def ensure_population_layer(data):
    layer = PopulationLayer.query.filter_by(
        source=data["source"],
        geography=data["geography"],
        year=data["year"],
    ).first()
    if layer is None:
        layer = PopulationLayer(**data)
        db.session.add(layer)
        db.session.flush()
        return layer

    for key, value in data.items():
        setattr(layer, key, value)
    db.session.flush()
    return layer


def seed_demo_data():
    with app.app_context():
        db.create_all()

        ensure_user(
            username="admin",
            full_name="System Administrator",
            staff_id="ADMIN001",
            phone_number="0123456789",
            role="admin",
            password="admin123",
        )
        ensure_user(
            username="responder1",
            full_name="Aisyah Rahman",
            staff_id="RESP001",
            phone_number="0174455001",
            role="responder",
            password="responder123",
        )

        shelters = [
            {
                "name": "DEMO Shelter Melaka Central",
                "address": "Ayer Keroh, Melaka",
                "latitude": 2.2469,
                "longitude": 102.2873,
                "shelter_type": "hospital",
                "capacity": 500,
                "current_occupancy": 210,
                "facilities": "medical,food,water,power",
                "contact_phone": "0611111111",
                "state": "Melaka",
                "district": "Melaka Tengah",
                "source": "Demo cleaned dataset",
            },
            {
                "name": "DEMO Shelter Johor Bahru North",
                "address": "Skudai, Johor",
                "latitude": 1.5338,
                "longitude": 103.6578,
                "shelter_type": "hospital",
                "capacity": 700,
                "current_occupancy": 430,
                "facilities": "medical,food,water,evacuation_bus",
                "contact_phone": "0722222222",
                "state": "Johor",
                "district": "Johor Bahru",
                "source": "Demo cleaned dataset",
            },
            {
                "name": "DEMO Shelter Selangor Klang Hub",
                "address": "Klang, Selangor",
                "latitude": 3.0402,
                "longitude": 101.4433,
                "shelter_type": "fire_station",
                "capacity": 900,
                "current_occupancy": 620,
                "facilities": "medical,food,water,command_center",
                "contact_phone": "0333333333",
                "state": "Selangor",
                "district": "Klang",
                "source": "Demo cleaned dataset",
            },
        ]

        shelter_records = [ensure_shelter(item) for item in shelters]

        resource_plan = [
            (shelter_records[0].id, "medical_kit", 180),
            (shelter_records[0].id, "personnel", 35),
            (shelter_records[1].id, "vehicle", 24),
            (shelter_records[1].id, "water", 1300),
            (shelter_records[2].id, "food", 2200),
            (shelter_records[2].id, "personnel", 54),
        ]
        for shelter_id, resource_type, quantity in resource_plan:
            ensure_resource(resource_type, shelter_id, quantity)

        now = datetime.utcnow()
        incidents = [
            {
                "incident_type": "chemical_spill",
                "location_name": "Batu Berendam Industrial Zone, Melaka",
                "latitude": 2.2571,
                "longitude": 102.2519,
                "severity": "high",
                "victim_count": 28,
                "description": "Ammonia leak detected in storage section",
                "reported_at": now - timedelta(hours=4),
            },
            {
                "incident_type": "fire",
                "location_name": "Pasir Gudang Industrial Area, Johor",
                "latitude": 1.4585,
                "longitude": 103.9039,
                "severity": "medium",
                "victim_count": 12,
                "description": "Warehouse fire under partial control",
                "reported_at": now - timedelta(hours=8),
            },
            {
                "incident_type": "explosion",
                "location_name": "Klang Port Industrial Belt, Selangor",
                "latitude": 3.0036,
                "longitude": 101.3991,
                "severity": "high",
                "victim_count": 35,
                "description": "Pipeline explosion with secondary fire risk",
                "reported_at": now - timedelta(hours=2),
            },
        ]
        incident_records = [ensure_incident(item) for item in incidents]

        alerts = [
            {
                "alert_type": "high",
                "location_name": "Batu Berendam Industrial Zone, Melaka",
                "latitude": 2.2571,
                "longitude": 102.2519,
                "message": "Evacuation advisory active within 2km radius",
                "victim_density": 0.74,
                "status": "active",
            },
            {
                "alert_type": "medium",
                "location_name": "Pasir Gudang Industrial Area, Johor",
                "latitude": 1.4585,
                "longitude": 103.9039,
                "message": "Resource convoy redirected to site entrance B",
                "victim_density": 0.38,
                "status": "acknowledged",
                "acknowledged_by": "admin",
                "acknowledged_at": now - timedelta(hours=1),
            },
            {
                "alert_type": "high",
                "location_name": "Klang Port Industrial Belt, Selangor",
                "latitude": 3.0036,
                "longitude": 101.3991,
                "message": "Secondary explosion risk, standby medical teams",
                "victim_density": 0.81,
                "status": "active",
            },
        ]
        for item in alerts:
            ensure_alert(item)

        predictions = [
            {
                "incident_id": incident_records[0].id,
                "model_type": "random_forest",
                "predicted_victim_count": 41,
                "predicted_occupancy_level": "near_capacity",
                "resource_cluster": 1,
                "confidence_score": 0.86,
            },
            {
                "incident_id": incident_records[1].id,
                "model_type": "logistic_regression",
                "predicted_victim_count": 19,
                "predicted_occupancy_level": "available",
                "resource_cluster": 2,
                "confidence_score": 0.73,
            },
            {
                "incident_id": incident_records[2].id,
                "model_type": "random_forest",
                "predicted_victim_count": 52,
                "predicted_occupancy_level": "overcrowded",
                "resource_cluster": 0,
                "confidence_score": 0.91,
            },
        ]
        for item in predictions:
            ensure_prediction(item)

        historical_incidents = [
            {
                "incident_type": "chemical_spill",
                "title": "Simulated ammonia leak near Batu Berendam industrial area",
                "location_name": "Batu Berendam Industrial Zone, Melaka",
                "state": "Melaka",
                "latitude": 2.2571,
                "longitude": 102.2519,
                "severity": "high",
                "casualty_count": 28,
                "incident_date": (now - timedelta(days=520)).date(),
                "source_name": "Simulated prototype dataset",
                "is_simulated": True,
                "notes": "Used to demonstrate historical incident weighting for heatmap risk.",
            },
            {
                "incident_type": "explosion",
                "title": "Simulated refinery explosion scenario near Sungai Udang",
                "location_name": "PETRONAS Melaka Refinery Complex, Melaka",
                "state": "Melaka",
                "latitude": 2.2847,
                "longitude": 102.1237,
                "severity": "high",
                "casualty_count": 35,
                "incident_date": (now - timedelta(days=760)).date(),
                "source_name": "Simulated prototype dataset",
                "is_simulated": True,
                "notes": "Prototype historical record for refinery and petrochemical risk.",
            },
            {
                "incident_type": "fire",
                "title": "Simulated manufacturing fire near Ayer Keroh",
                "location_name": "Ayer Keroh Industrial Area, Melaka",
                "state": "Melaka",
                "latitude": 2.2624,
                "longitude": 102.2861,
                "severity": "medium",
                "casualty_count": 8,
                "incident_date": (now - timedelta(days=330)).date(),
                "source_name": "Simulated prototype dataset",
                "is_simulated": True,
                "notes": "Prototype historical record for manufacturing fire exposure.",
            },
            {
                "incident_type": "toxic_gas",
                "title": "Simulated toxic gas release near Pasir Gudang",
                "location_name": "Pasir Gudang Industrial Area, Johor",
                "state": "Johor",
                "latitude": 1.4585,
                "longitude": 103.9039,
                "severity": "high",
                "casualty_count": 42,
                "incident_date": (now - timedelta(days=620)).date(),
                "source_name": "Simulated prototype dataset",
                "is_simulated": True,
                "notes": "Prototype cross-state record for later Johor heatmap testing.",
            },
            {
                "incident_type": "explosion",
                "title": "Simulated pipeline explosion near Klang industrial belt",
                "location_name": "Klang Port Industrial Belt, Selangor",
                "state": "Selangor",
                "latitude": 3.0036,
                "longitude": 101.3991,
                "severity": "high",
                "casualty_count": 35,
                "incident_date": (now - timedelta(days=410)).date(),
                "source_name": "Simulated prototype dataset",
                "is_simulated": True,
                "notes": "Prototype cross-state record for later Selangor heatmap testing.",
            },
        ]
        for item in historical_incidents:
            ensure_historical_incident(item)

        population_layers = [
            {
                "name": "DOSM/OpenDOSM state population proxy - Melaka",
                "source": "OpenDOSM prototype proxy",
                "geography": "Melaka",
                "year": 2025,
                "population_count": 1030000,
                "population_density_per_km2": 580,
                "resolution": "state",
                "source_url": "https://open.dosm.gov.my/",
                "notes": "Prototype value used until district-level OpenDOSM or WorldPop raster extraction is added.",
            },
            {
                "name": "DOSM/OpenDOSM state population proxy - Johor",
                "source": "OpenDOSM prototype proxy",
                "geography": "Johor",
                "year": 2025,
                "population_count": 4100000,
                "population_density_per_km2": 210,
                "resolution": "state",
                "source_url": "https://open.dosm.gov.my/",
                "notes": "Prototype value used until district-level OpenDOSM or WorldPop raster extraction is added.",
            },
            {
                "name": "DOSM/OpenDOSM state population proxy - Selangor",
                "source": "OpenDOSM prototype proxy",
                "geography": "Selangor",
                "year": 2025,
                "population_count": 7300000,
                "population_density_per_km2": 1000,
                "resolution": "state",
                "source_url": "https://open.dosm.gov.my/",
                "notes": "Prototype value used until district-level OpenDOSM or WorldPop raster extraction is added.",
            },
        ]
        for item in population_layers:
            ensure_population_layer(item)

        db.session.commit()

        print("Demo data seeded/updated successfully.")
        print(f"Users: {User.query.count()}")
        print(f"Shelters: {Shelter.query.count()}")
        print(f"Resources: {Resource.query.count()}")
        print(f"Incidents: {Incident.query.count()}")
        print(f"Alerts: {Alert.query.count()}")
        print(f"Predictions: {Prediction.query.count()}")
        print(f"Industrial zones: {IndustrialZone.query.count()}")
        print(f"Historical incidents: {HistoricalIncident.query.count()}")
        print(f"Population layers: {PopulationLayer.query.count()}")


if __name__ == "__main__":
    seed_demo_data()
