# routes/schools.py
import csv
import os
from flask import jsonify, request
from .auth import login_required

CSV_PATH = os.path.join(os.path.dirname(__file__), '..', '..', 'datasets', 'schools_district.csv')

def _load_district_data():
    """Load and aggregate 2022 primary + secondary school counts per district."""
    data = {}
    try:
        with open(CSV_PATH, encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row['district'] == 'All Districts':
                    continue
                if row['stage'] not in ['primary', 'secondary']:
                    continue
                if row['date'] != '2022-01-01':
                    continue
                key = (row['state'], row['district'])
                if key not in data:
                    data[key] = {
                        'state': row['state'],
                        'district': row['district'],
                        'primary_schools': 0,
                        'secondary_schools': 0
                    }
                data[key][f"{row['stage']}_schools"] = int(row['schools'])
    except Exception as e:
        print(f"Warning: Could not load schools CSV: {e}")
    return list(data.values())


def register_schools_routes(app):
    # Cache on first load
    _cache = {}

    def get_data():
        if 'data' not in _cache:
            _cache['data'] = _load_district_data()
        return _cache['data']

    @app.route('/api/schools/districts', methods=['GET'])
    @login_required
    def get_all_districts():
        state_filter = request.args.get('state')
        data = get_data()
        if state_filter:
            data = [d for d in data if d['state'].lower() == state_filter.lower()]
        return jsonify(data)

    @app.route('/api/schools/districts/<state>/<district>', methods=['GET'])
    @login_required
    def get_district_schools(state, district):
        data = get_data()
        for entry in data:
            if (entry['state'].lower() == state.lower() and
                    entry['district'].lower() == district.lower()):
                return jsonify(entry)
        return jsonify({'error': 'District not found', 'state': state, 'district': district}), 404
