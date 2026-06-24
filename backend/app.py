# app.py
import os
from pathlib import Path
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from .config import Config
from .models.user import db, User
from .models.shelter import Shelter
from .models.resource import Resource
from .models.incident import Incident
from .models.alert import Alert
from .models.prediction import Prediction
from .models.risk_data import HistoricalIncident, IndustrialZone, PopulationLayer
from .routes.auth import register_routes
from .routes.shelters import register_shelter_routes
from .routes.resources import register_resource_routes
from .routes.incidents import register_incident_routes
from .routes.alerts import register_alert_routes
from .routes.geodata import register_geodata_routes
from .routes.predictions import register_prediction_routes
from .routes.risk_data import register_risk_data_routes
from .routes.schools import register_schools_routes
from .routes.project_status import register_project_status_routes
from .routes.reports import register_report_routes
from .routes.population import population_bp

app = Flask(__name__)
app.config.from_object(Config)
CORS(app)
db.init_app(app)
FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"

# Register all routes
register_routes(app)
register_shelter_routes(app)
register_resource_routes(app)
register_incident_routes(app)
register_alert_routes(app)
register_geodata_routes(app)
register_prediction_routes(app)
register_risk_data_routes(app)
register_schools_routes(app)
register_project_status_routes(app)
register_report_routes(app)
app.register_blueprint(population_bp)

@app.route('/')
def home():
    return jsonify({
        'message': 'Industrial Disaster Risk Prediction API',
        'version': '1.0',
        'status': 'running',
        'geospatial_support': True
    })

@app.route('/api/health')
def health():
    return jsonify({'status': 'healthy'})


@app.route('/login')
def login_page():
    return send_from_directory(FRONTEND_DIR, 'login.html')


@app.route('/register')
def register_page():
    return send_from_directory(FRONTEND_DIR, 'register.html')


@app.route('/dashboard')
def dashboard_page():
    return send_from_directory(FRONTEND_DIR, 'index.html')

@app.route('/shelters')
def shelters_page():
    return send_from_directory(FRONTEND_DIR, 'shelters.html')


@app.route('/responders')
def responders_page():
    return send_from_directory(FRONTEND_DIR, 'responders.html')


@app.route('/incidents')
def incidents_page():
    return send_from_directory(FRONTEND_DIR, 'incidents.html')


@app.route('/alerts')
def alerts_page():
    return send_from_directory(FRONTEND_DIR, 'alerts.html')


@app.route('/methodology')
def methodology_page():
    return send_from_directory(FRONTEND_DIR, 'methodology.html')


@app.route('/reports')
@app.route('/analytics')
def reports_page():
    return send_from_directory(FRONTEND_DIR, 'reports.html')


@app.route('/industrial-zones-viewer')
def industrial_zones_viewer():
    return send_from_directory(FRONTEND_DIR, 'index.html')


@app.route('/frontend/<path:filename>')
def frontend_assets(filename):
    return send_from_directory(FRONTEND_DIR, filename)

def init_db():
    with app.app_context():
        db.create_all()
        print("✅ Tables created: users, shelters, resources, incidents, alerts, predictions, risk data")
        
        # Create admin if not exists
        if not User.query.filter_by(username='admin').first():
            admin = User(
                username='admin',
                full_name='System Administrator',
                staff_id='ADMIN001',
                phone_number='0123456789',
                role='admin'
            )
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
            print("✅ Admin created: admin / admin123")
        
        # Create responder if not exists
        if not User.query.filter_by(username='responder').first():
            responder = User(
                username='responder',
                full_name='Field Responder',
                staff_id='RESP002',
                phone_number='0198765432',
                role='responder'
            )
            responder.set_password('responder123')
            db.session.add(responder)
            db.session.commit()
            print("✅ Responder created: responder / responder123")
        
        # Create sample resources if none exist
        if Resource.query.count() == 0:
            shelters = Shelter.query.all()
            if shelters:
                sample_resources = [
                    Resource(resource_type='medical_kit', quantity=50, shelter_id=shelters[0].id),
                    Resource(resource_type='vehicle', quantity=5, shelter_id=shelters[0].id),
                    Resource(resource_type='personnel', quantity=20, shelter_id=shelters[0].id),
                ]
                for r in sample_resources:
                    db.session.add(r)
                db.session.commit()
                print("✅ Sample resources created")

if __name__ == '__main__':
    init_db()
    port = int(os.getenv('FLASK_PORT', 5000))
    host = os.getenv('FLASK_HOST', '127.0.0.1')
    debug = os.getenv('FLASK_ENV') == 'development'
    
    print(f"\n🚀 Server running at http://{host}:{port}")
    print("\n📝 Available Endpoints:")
    print("   POST /api/login")
    print("   POST /api/register")
    print("   GET  /api/shelters")
    print("   GET  /api/resources")
    print("   GET  /api/incidents")
    print("   GET  /api/alerts")
    print("   GET  /api/alerts/active")
    print("   GET  /api/industrial-zones")
    print("   GET  /api/industrial-zones/plot")
    print("   POST /api/industrial-zones/refresh")
    print("   GET  /api/predictions")
    print("   POST /api/predictions/predict/<incident_id>")
    print("   POST /api/population/impact")
    print("   GET  /api/schools/districts")
    print("   GET  /login")
    print("   GET  /register")
    print("   GET  /dashboard")
    print("   GET  /shelters")
    print("   GET  /responders")
    print("   GET  /incidents")
    print("   GET  /alerts")
    print("   GET  /methodology")
    print("   GET  /reports")
    print("   GET  /industrial-zones-viewer")
    print("\n")
    app.run(debug=debug, host=host, port=port)
