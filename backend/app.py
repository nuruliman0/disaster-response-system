# app.py
from flask import Flask, jsonify
from flask_cors import CORS
from config import Config
from models.user import db, User
from routes.auth import register_routes


app = Flask(__name__)
app.config.from_object(Config)
CORS(app)
db.init_app(app)

# Register routes
register_routes(app)


@app.route('/')
def home():
    return jsonify({
        'message': 'Industrial Disaster Risk Prediction API',
        'status': 'running'
    })


@app.route('/api/health')
def health():
    return jsonify({'status': 'healthy'})


def init_db():
    """Create all tables and add admin user"""
    with app.app_context():
        db.create_all()
        print("✅ Tables created: users")

        # Check if admin exists
        if not User.query.filter_by(username='admin').first():
            admin = User(
                username='admin',
                full_name='System Administrator',
                staff_id='ADMIN001',
                phone_number='0137645056',
                role='admin1'
            )
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
            print("✅ Admin user created: admin / admin123")


if __name__ == '__main__':
    init_db()
    print("\n🚀 Server running at http://127.0.0.1:5000\n")
    app.run(debug=True, host='127.0.0.1', port=5000)
