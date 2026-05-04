from backend.app import app
from backend.models.user import db
from backend.models.alert import Alert
from backend.models.incident import Incident

with app.app_context():
    incidents = Incident.query.all()
    alerts = Alert.query.all()
    print("Incidents:", len(incidents))
    print("Alerts:", len(alerts))
