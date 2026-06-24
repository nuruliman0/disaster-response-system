#!/usr/bin/env python3
"""
Flask API endpoints for disaster population impact analysis.
Integrate with your main Flask app.
"""

from flask import Blueprint, request, jsonify
from backend.utils.population_impact import (
    PopulationCalculator,
    DisasterIncident,
    calculate_impact,
    get_affected_districts
)
import logging

# Create blueprint
population_bp = Blueprint('population', __name__, url_prefix='/api/population')

logger = logging.getLogger(__name__)


@population_bp.route('/impact', methods=['POST'])
def calculate_population_impact():
    """
    Calculate affected population for a disaster.
    
    Expected JSON:
    {
        "longitude": 101.5,
        "latitude": 3.03,
        "radius_km": 15,
        "include_breakdown": true
    }
    
    Returns:
    {
        "success": true,
        "affected_districts_count": 4,
        "total_affected_population": 1860030,
        "affected_districts": [...]
    }
    """
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['longitude', 'latitude', 'radius_km']
        if not all(field in data for field in required_fields):
            return jsonify({
                'success': False,
                'error': f'Missing required fields: {required_fields}'
            }), 400
        
        # Extract parameters
        longitude = float(data['longitude'])
        latitude = float(data['latitude'])
        radius_km = float(data['radius_km'])
        include_breakdown = data.get('include_breakdown', True)
        
        # Validate ranges
        if not (-180 <= longitude <= 180):
            return jsonify({
                'success': False,
                'error': 'Longitude must be between -180 and 180'
            }), 400
        
        if not (-90 <= latitude <= 90):
            return jsonify({
                'success': False,
                'error': 'Latitude must be between -90 and 90'
            }), 400
        
        if radius_km <= 0 or radius_km > 500:
            return jsonify({
                'success': False,
                'error': 'Radius must be between 0 and 500 km'
            }), 400
        
        # Calculate impact
        result = calculate_impact(longitude, latitude, radius_km, include_breakdown)
        
        return jsonify(result), 200
    
    except ValueError as e:
        logger.error(f"ValueError in calculate_population_impact: {e}")
        return jsonify({
            'success': False,
            'error': f'Invalid parameter values: {str(e)}'
        }), 400
    
    except Exception as e:
        logger.error(f"Error in calculate_population_impact: {e}")
        return jsonify({
            'success': False,
            'error': 'Internal server error'
        }), 500


@population_bp.route('/impact/incident', methods=['POST'])
def calculate_incident_impact():
    """
    Calculate affected population for a disaster incident with metadata.
    
    Expected JSON:
    {
        "incident_id": "FLOOD-2026-001",
        "name": "Klang Valley Flood",
        "longitude": 101.5,
        "latitude": 3.03,
        "radius_km": 15,
        "incident_type": "flood",
        "severity": "high"
    }
    
    Returns detailed incident impact assessment.
    """
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = [
            'incident_id', 'name', 'longitude', 'latitude',
            'radius_km', 'incident_type', 'severity'
        ]
        
        if not all(field in data for field in required_fields):
            return jsonify({
                'success': False,
                'error': f'Missing required fields: {required_fields}'
            }), 400
        
        # Create incident object
        incident = DisasterIncident(
            incident_id=data['incident_id'],
            name=data['name'],
            longitude=float(data['longitude']),
            latitude=float(data['latitude']),
            radius_km=float(data['radius_km']),
            incident_type=data['incident_type'],
            severity=data['severity']
        )
        
        # Calculate impact
        calculator = PopulationCalculator()
        result = calculator.calculate_for_incident(incident)
        
        return jsonify(result), 200
    
    except ValueError as e:
        logger.error(f"ValueError in calculate_incident_impact: {e}")
        return jsonify({
            'success': False,
            'error': f'Invalid parameter values: {str(e)}'
        }), 400
    
    except Exception as e:
        logger.error(f"Error in calculate_incident_impact: {e}")
        return jsonify({
            'success': False,
            'error': 'Internal server error'
        }), 500


@population_bp.route('/affected-districts', methods=['GET'])
def get_affected_districts_endpoint():
    """
    Get list of affected districts for a location and radius.
    
    Query parameters:
    - longitude: float
    - latitude: float
    - radius_km: float
    
    Returns list of affected districts.
    """
    try:
        # Get query parameters
        longitude = request.args.get('longitude', type=float)
        latitude = request.args.get('latitude', type=float)
        radius_km = request.args.get('radius_km', type=float)
        
        # Validate
        if longitude is None or latitude is None or radius_km is None:
            return jsonify({
                'success': False,
                'error': 'Missing required query parameters: longitude, latitude, radius_km'
            }), 400
        
        # Get affected districts
        districts = get_affected_districts(longitude, latitude, radius_km)
        
        return jsonify({
            'success': True,
            'count': len(districts),
            'districts': [
                {
                    'district_name': d.district_name,
                    'state': d.state,
                    'total_population': d.total_population,
                    'affected_population': d.affected_population,
                    'overlap_percentage': d.overlap_percentage,
                    'affected_ratio': d.affected_ratio
                }
                for d in districts
            ]
        }), 200
    
    except Exception as e:
        logger.error(f"Error in get_affected_districts_endpoint: {e}")
        return jsonify({
            'success': False,
            'error': 'Internal server error'
        }), 500


@population_bp.route('/health', methods=['GET'])
def health_check():
    """Check if population calculator is ready."""
    try:
        calculator = PopulationCalculator()
        return jsonify({
            'success': True,
            'status': 'operational',
            'message': 'Population impact calculator is ready'
        }), 200
    
    except Exception as e:
        logger.error(f"Error in health_check: {e}")
        return jsonify({
            'success': False,
            'status': 'error',
            'message': str(e)
        }), 503


# Integration instructions
"""
To integrate this with your main Flask app in backend/app.py:

    from backend.routes.population import population_bp
    
    app = Flask(__name__)
    
    # Register blueprint
    app.register_blueprint(population_bp)

API Usage Examples:

1. Calculate impact via location and radius:
   POST /api/population/impact
   {
       "longitude": 101.5,
       "latitude": 3.03,
       "radius_km": 15,
       "include_breakdown": true
   }

2. Calculate impact for incident with metadata:
   POST /api/population/impact/incident
   {
       "incident_id": "FLOOD-2026-001",
       "name": "Klang Valley Flood",
       "longitude": 101.5,
       "latitude": 3.03,
       "radius_km": 15,
       "incident_type": "flood",
       "severity": "high"
   }

3. Get affected districts only:
   GET /api/population/affected-districts?longitude=101.5&latitude=3.03&radius_km=15

4. Health check:
   GET /api/population/health
"""
