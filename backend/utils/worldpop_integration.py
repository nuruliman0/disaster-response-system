"""
WorldPop API Integration Module

Fetches gridded population data from WorldPop API for more accurate
victim prediction than state-level density averages.

References:
- WorldPop API: https://www.worldpop.org/rest/
- Malaysia dataset: id=24730 (Most recent year)
- Resolution: 100m × 100m grid cells
- License: CC-BY 4.0 (Open source)
"""

import requests
import json
import math
from typing import Tuple, Optional, Dict, List
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


class WorldPopAPI:
    """
    Interface to WorldPop REST API for population data.
    
    Usage:
        worldpop = WorldPopAPI()
        
        # Get population density at point
        density = worldpop.get_population_density(
            latitude=2.19,
            longitude=102.65
        )
        
        # Get total population in radius
        population = worldpop.get_population_in_radius(
            latitude=2.19,
            longitude=102.65,
            radius_km=3.5
        )
    """
    
    BASE_URL = "https://www.worldpop.org/rest/data"
    MALAYSIA_IDENTIFIER = "MYS"
    CACHE_DIR = Path(__file__).parent.parent.parent / "data" / "population" / "worldpop_cache"
    
    def __init__(self, use_cache=True):
        """
        Initialize WorldPop API client.
        
        Args:
            use_cache: Cache results locally to avoid repeated API calls
        """
        self.use_cache = use_cache
        if use_cache:
            self.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self.session = requests.Session()
    
    @staticmethod
    def _get_cache_path(lat: float, lon: float, radius: float) -> Path:
        """Generate cache file path for query."""
        filename = f"worldpop_{lat:.4f}_{lon:.4f}_r{radius:.1f}.json"
        return WorldPopAPI.CACHE_DIR / filename
    
    def _load_cache(self, lat: float, lon: float, radius: float) -> Optional[Dict]:
        """Load cached result if exists."""
        if not self.use_cache:
            return None
        
        cache_path = self._get_cache_path(lat, lon, radius)
        if cache_path.exists():
            try:
                with open(cache_path, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Cache load failed: {e}")
        
        return None
    
    def _save_cache(self, lat: float, lon: float, radius: float, data: Dict):
        """Save result to cache."""
        if not self.use_cache:
            return
        
        try:
            cache_path = self._get_cache_path(lat, lon, radius)
            with open(cache_path, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.warning(f"Cache save failed: {e}")
    
    def get_population_density(self, latitude: float, longitude: float) -> Dict:
        """
        Get population density at a specific point.
        
        Args:
            latitude: Latitude (-90 to 90)
            longitude: Longitude (-180 to 180)
        
        Returns:
            Dict with 'density_per_km2' and 'confidence'
        """
        try:
            # Query WorldPop for point data
            url = f"{self.BASE_URL}/pop/wpgp"
            params = {
                'identifier': self.MALAYSIA_IDENTIFIER,
                'format': 'json',
                'latitude': latitude,
                'longitude': longitude,
            }
            
            response = self.session.get(url, params=params, timeout=5)
            response.raise_for_status()
            
            data = response.json()
            
            # Extract density from response
            if 'data' in data and len(data['data']) > 0:
                population_count = data['data'][0].get('total_population', 0)
                # Assume 100m × 100m cell = 0.01 km²
                density = (population_count / 0.01) if population_count > 0 else 0
                
                return {
                    'density_per_km2': density,
                    'population_in_cell': population_count,
                    'source': 'WorldPop API',
                    'confidence': 0.85,
                }
            else:
                # Fallback if no data
                return {
                    'density_per_km2': 0,
                    'source': 'WorldPop API (no data)',
                    'confidence': 0.3,
                }
                
        except Exception as e:
            logger.error(f"WorldPop API error: {e}")
            return {
                'density_per_km2': 0,
                'source': 'WorldPop API error',
                'confidence': 0.0,
                'error': str(e),
            }
    
    def get_population_in_radius(
        self,
        latitude: float,
        longitude: float,
        radius_km: float
    ) -> Dict:
        """
        Estimate total population within a radius of a point.
        
        Since WorldPop API doesn't directly support radius queries,
        we approximate by querying the center point and extrapolating.
        
        Args:
            latitude: Center latitude
            longitude: Center longitude
            radius_km: Radius in kilometers
        
        Returns:
            Dict with 'population_in_radius' and 'method'
        """
        
        # Check cache first
        cached = self._load_cache(latitude, longitude, radius_km)
        if cached:
            return cached
        
        try:
            # Get density at center point
            center_data = self.get_population_density(latitude, longitude)
            density = center_data.get('density_per_km2', 0)
            
            # Calculate area
            area_km2 = math.pi * radius_km * radius_km
            
            # Estimate population (assuming uniform density in radius)
            # Note: This is still an approximation - WorldPop API doesn't support
            # proper radius-based queries. For better accuracy, use GeoTIFF files.
            population = int(area_km2 * density)
            
            result = {
                'population_in_radius': population,
                'latitude': latitude,
                'longitude': longitude,
                'radius_km': radius_km,
                'area_km2': round(area_km2, 2),
                'density_used': density,
                'method': 'WorldPop REST API (center-point estimation)',
                'confidence': 0.65,  # Lower confidence for approximation
                'note': 'For production: Use GeoTIFF raster for exact cell summation',
            }
            
            # Save to cache
            self._save_cache(latitude, longitude, radius_km, result)
            
            return result
            
        except Exception as e:
            logger.error(f"Error calculating population in radius: {e}")
            return {
                'population_in_radius': 0,
                'error': str(e),
                'method': 'WorldPop API error',
                'confidence': 0.0,
            }


class DOSMDistrictData:
    """
    Alternative: Use DOSM (Malaysia Department of Statistics) district-level data.
    
    Usage:
        dosm = DOSMDistrictData()
        density = dosm.get_district_density(latitude=2.19, longitude=102.65)
    """
    
    # Sample DOSM district data (replace with real data from https://open.dosm.gov.my/)
    DISTRICT_DATA = {
        'melaka_tengah': {'population': 243200, 'area_km2': 420, 'state': 'Melaka'},
        'johor_bahru': {'population': 889300, 'area_km2': 2236, 'state': 'Johor'},
        'shah_alam': {'population': 497600, 'area_km2': 315, 'state': 'Selangor'},
        # Add more districts as needed
    }
    
    @staticmethod
    def get_district_density(latitude: float, longitude: float) -> Dict:
        """
        Get population density for district containing point.
        
        Note: This requires reverse-geocoding (latitude/longitude → district name).
        For now, returns average or requires manual lookup.
        """
        
        # Simplified: just return average for now
        total_pop = sum(d['population'] for d in DOSMDistrictData.DISTRICT_DATA.values())
        total_area = sum(d['area_km2'] for d in DOSMDistrictData.DISTRICT_DATA.values())
        avg_density = total_pop / total_area if total_area > 0 else 0
        
        return {
            'density_per_km2': avg_density,
            'source': 'DOSM Malaysia (district average)',
            'confidence': 0.70,
            'method': 'DOSM district aggregation',
        }


def get_population_for_prediction(
    latitude: float,
    longitude: float,
    radius_km: float,
    use_worldpop: bool = True,
    fallback_to_dosm: bool = True
) -> Dict:
    """
    Main function: Get population for disaster prediction.
    
    Tries WorldPop first, falls back to DOSM, then to demo density.
    
    Args:
        latitude: Incident latitude
        longitude: Incident longitude
        radius_km: Affected radius in km
        use_worldpop: Try WorldPop API
        fallback_to_dosm: Fall back to DOSM if WorldPop fails
    
    Returns:
        Dict with 'population_in_radius', 'density', 'source', 'confidence'
    """
    
    # Try WorldPop first
    if use_worldpop:
        try:
            api = WorldPopAPI(use_cache=True)
            result = api.get_population_in_radius(latitude, longitude, radius_km)
            
            if result.get('population_in_radius', 0) > 0 and result.get('confidence', 0) > 0.5:
                return result
        except Exception as e:
            logger.warning(f"WorldPop failed: {e}")
    
    # Fall back to DOSM
    if fallback_to_dosm:
        try:
            dosm_data = DOSMDistrictData.get_district_density(latitude, longitude)
            area_km2 = math.pi * radius_km * radius_km
            population = int(area_km2 * dosm_data['density_per_km2'])
            
            return {
                'population_in_radius': population,
                'area_km2': round(area_km2, 2),
                'density_per_km2': dosm_data['density_per_km2'],
                'radius_km': radius_km,
                'source': 'DOSM Malaysia',
                'confidence': dosm_data['confidence'],
            }
        except Exception as e:
            logger.warning(f"DOSM failed: {e}")
    
    # Final fallback: Demo density (from existing system)
    logger.warning("Using demo fallback density")
    area_km2 = math.pi * radius_km * radius_km
    demo_density = 350  # Default
    population = int(area_km2 * demo_density)
    
    return {
        'population_in_radius': population,
        'area_km2': round(area_km2, 2),
        'density_per_km2': demo_density,
        'radius_km': radius_km,
        'source': 'Demo/Fallback density',
        'confidence': 0.4,
    }
