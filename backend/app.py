# app.py
from flask import Flask, jsonify
from flask_cors import CORS
from .config import Config
from .models.user import db, User
from .routes.auth import register_routes
from .models.shelter import Shelter
from .routes.shelters import register_shelter_routes

app = Flask(__name__)
app.config.from_object(Config)
CORS(app)
db.init_app(app)

# Register all routes
register_routes(app)
register_shelter_routes(app)

@app.route('/')
def home():
    return jsonify({
        'message': 'Industrial Disaster Risk Prediction API',
        'version': '1.0',
        'status': 'running'
    })

@app.route('/api/health')
def health():
    return jsonify({'status': 'healthy'})

def init_db():
    with app.app_context():
        db.create_all()  # This now creates users AND shelters
        print("✅ Tables created: users, shelters")
        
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

if __name__ == '__main__':
    init_db()
    print("\n🚀 Server running at http://127.0.0.1:5000")
    print("📝 Endpoints:")
    print("   POST /api/register - Register new user")
    print("   POST /api/login    - Login")
    print("   GET  /api/me       - Get current user\n")
    app.run(debug=True, host='127.0.0.1', port=5000)
