"""
Shelter Occupancy Prediction Model

Simple rule-based system (not ML yet) to predict how many people
will go to each shelter after an industrial disaster.

Later: Can replace with actual ML model trained on historical data.
"""

from typing import List, Dict
from math import sqrt


class OccupancyPredictor:
    """
    Predict how shelter occupancy will change after a disaster.
    
    Example:
        predictor = OccupancyPredictor()
        occupancy = predictor.predict_shelter_occupancy(
            incident_location=(2.19, 102.65),
            predicted_victims=500,
            incident_type='chemical_spill',
            incident_severity='high'
        )
        # Returns: [
        #   {'shelter_id': 1, 'name': 'Melaka Hospital', 'predicted_occupancy': 320},
        #   {'shelter_id': 5, 'name': 'Sports Complex', 'predicted_occupancy': 180},
        # ]
    """
    
    # How many displaced people are allocated to each evacuation shelter type.
    SHELTER_TYPE_DISTRIBUTION = {
        'public_hall': 0.30,
        'community_center': 0.30,
        'community_centre': 0.30,
        'school': 0.25,
        'university': 0.20,
        'stadium': 0.25,
    }
    
    # Priority order (closer = better)
    SHELTER_PRIORITY = {
        'public_hall': 1,
        'community_center': 1,
        'community_centre': 1,
        'school': 2,
        'university': 3,
        'stadium': 4,
    }
    
    # Severity multiplier (affects how many people use each shelter)
    SEVERITY_MULTIPLIER = {
        'low': 0.3,                    # Few people need shelter
        'medium': 0.6,                 # More people need shelter
        'high': 1.0,                   # Maximum displacement
    }
    
    @staticmethod
    def calculate_distance(lat1, lon1, lat2, lon2):
        """Calculate distance between two coordinates (km)."""
        # Simple Euclidean distance (good enough for short distances)
        lat_diff = (lat2 - lat1) * 111  # 1 degree ≈ 111 km
        lon_diff = (lon2 - lon1) * 111 * 0.866  # Adjust for latitude
        return sqrt(lat_diff ** 2 + lon_diff ** 2)
    
    def predict_shelter_occupancy(
        self,
        incident_location: tuple,      # (latitude, longitude)
        predicted_victims: int,        # How many people affected
        incident_type: str,            # 'chemical_spill', 'fire', 'explosion'
        incident_severity: str,        # 'low', 'medium', 'high'
        shelters: List[Dict]           # List of shelter objects
    ) -> List[Dict]:
        """
        Predict occupancy for each shelter after disaster.
        
        Args:
            incident_location: (lat, lon) tuple
            predicted_victims: Number of victims
            incident_type: Type of industrial disaster
            incident_severity: Severity level
            shelters: List of shelter dicts from database
        
        Returns:
            List of dicts with predicted occupancy for each shelter
        """
        
        if not shelters:
            return []
        
        severity_mult = self.SEVERITY_MULTIPLIER.get(incident_severity, 1.0)
        incident_lat, incident_lon = incident_location
        
        predictions = []
        
        for shelter in shelters:
            shelter_type = shelter.get('shelter_type', 'community_center')
            current_occ = shelter.get('current_occupancy', 0)
            capacity = shelter.get('capacity', 0)
            
            # 1. How many victims go to this shelter type?
            type_percentage = self.SHELTER_TYPE_DISTRIBUTION.get(shelter_type, 0.05)
            victims_to_shelter = int(predicted_victims * type_percentage * severity_mult)
            
            # 2. Distance bonus/penalty (closer shelters get more people)
            distance = self.calculate_distance(
                incident_lat, incident_lon,
                shelter.get('latitude'), shelter.get('longitude')
            )
            
            # Within 5km = high priority, 5-10km = medium, >10km = low
            if distance < 5:
                distance_multiplier = 1.2  # 20% more people
            elif distance < 10:
                distance_multiplier = 1.0
            else:
                distance_multiplier = 0.6  # 40% fewer people
            
            victims_to_shelter = int(victims_to_shelter * distance_multiplier)
            
            # 3. Medical capability bonus (hospitals get extra victims)
            if shelter.get('has_toxicology_lab'):
                victims_to_shelter = int(victims_to_shelter * 1.3)  # +30%
            
            # 4. Calculate final occupancy
            predicted_occupancy = current_occ + victims_to_shelter
            available_space = max(0, capacity - predicted_occupancy)
            occupancy_percentage = int((predicted_occupancy / capacity * 100)) if capacity > 0 else 0
            
            predictions.append({
                'shelter_id': shelter.get('id'),
                'shelter_ref': shelter.get('shelter_ref') or (
                    f"registered:{shelter.get('id')}" if shelter.get('id') else f"candidate:{shelter.get('candidate_id')}"
                ),
                'record_scope': shelter.get('record_scope') or ('registered' if shelter.get('id') else 'candidate'),
                'shelter_name': shelter.get('name'),
                'shelter_type': shelter_type,
                'current_occupancy': current_occ,
                'predicted_occupancy': predicted_occupancy,
                'capacity': capacity,
                'available_space': available_space,
                'occupancy_percentage': occupancy_percentage,
                'distance_km': round(distance, 2),
                'is_over_capacity': predicted_occupancy > capacity,
                'predicted_new_arrivals': victims_to_shelter,
            })
        
        # Sort by priority: hospitals first, then by distance
        predictions.sort(
            key=lambda x: (
                self.SHELTER_PRIORITY.get(x['shelter_type'], 999),
                x['distance_km']
            )
        )
        
        return predictions


def predict_shelter_occupancy_simple(
    incident_location,
    predicted_victims,
    incident_type,
    incident_severity,
    shelters
):
    """
    Convenience function to predict occupancy.
    
    Usage:
        from backend.utils.occupancy_predictor import predict_shelter_occupancy_simple
        
        predictions = predict_shelter_occupancy_simple(
            incident_location=(2.19, 102.65),
            predicted_victims=500,
            incident_type='chemical_spill',
            incident_severity='high',
            shelters=shelter_list_from_db
        )
    """
    predictor = OccupancyPredictor()
    return predictor.predict_shelter_occupancy(
        incident_location,
        predicted_victims,
        incident_type,
        incident_severity,
        shelters
    )
