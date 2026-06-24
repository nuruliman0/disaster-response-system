#!/usr/bin/env python3
"""
Disaster Population Impact Calculator - Backend Integration Module

This module provides functions to calculate affected population for disasters.
Can be integrated with the Flask backend or used standalone.
"""

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point
from pathlib import Path
from typing import Tuple, Dict, List, Optional
from dataclasses import dataclass, asdict
import json


@dataclass
class DisasterIncident:
    """Data class for disaster incident."""
    incident_id: str
    name: str
    longitude: float
    latitude: float
    radius_km: float
    incident_type: str  # e.g., 'flood', 'earthquake', 'landslide'
    severity: str  # 'low', 'medium', 'high', 'critical'


@dataclass
class AffectedDistrict:
    """Data class for affected district info."""
    district_name: str
    state: str
    total_population: float
    affected_population: float
    overlap_percentage: float
    affected_ratio: float  # 0 to 1


class PopulationCalculator:
    """Production-grade affected population calculator."""
    
    _instance = None
    _gdf = None
    
    def __new__(cls):
        """Singleton pattern - only load GeoJSON once."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """Initialize calculator (loads GeoJSON once)."""
        if PopulationCalculator._gdf is None:
            self._load_geojson()
    
    @staticmethod
    def _load_geojson():
        """Load the merged population GeoJSON."""
        # Try multiple paths to find the GeoJSON
        possible_paths = [
            Path(__file__).parent.parent.parent / "data/malaysia_population_map.geojson",
            Path(__file__).parent / "data/malaysia_population_map.geojson",
        ]
        
        geojson_path = None
        for path in possible_paths:
            if path.exists():
                geojson_path = path
                break
        
        if geojson_path is None:
            raise FileNotFoundError(
                f"Population GeoJSON not found. Tried:\n" +
                "\n".join(f"  - {p}" for p in possible_paths) +
                f"\nRun merge_population_geojson.py first."
            )
        
        PopulationCalculator._gdf = gpd.read_file(str(geojson_path))
        PopulationCalculator._gdf = PopulationCalculator._gdf.set_crs("EPSG:4326")
    
    def calculate(
        self,
        longitude: float,
        latitude: float,
        radius_km: float,
        return_breakdown: bool = True
    ) -> Dict:
        """
        Calculate affected population for a disaster.
        
        Args:
            longitude: Incident longitude
            latitude: Incident latitude
            radius_km: Impact radius in kilometers
            return_breakdown: Include district-level breakdown
        
        Returns:
            Dictionary with impact assessment results
        """
        # Convert radius from km to degrees
        radius_degrees = radius_km / 111.32
        
        # Create incident buffer
        incident_point = Point(longitude, latitude)
        buffer_circle = incident_point.buffer(radius_degrees)
        
        # Find intersecting districts
        affected_gdf = PopulationCalculator._gdf[
            PopulationCalculator._gdf.intersects(buffer_circle)
        ].copy()
        
        if len(affected_gdf) == 0:
            return {
                'success': True,
                'affected_districts_count': 0,
                'total_affected_population': 0,
                'affected_districts': [],
                'incident_location': {'longitude': longitude, 'latitude': latitude},
                'impact_radius_km': radius_km,
            }
        
        # Calculate population impact per district
        affected_districts = []
        total_affected = 0
        
        for idx, district in affected_gdf.iterrows():
            population = district.get('population', 0)
            
            if pd.isna(population):
                continue
            
            # Calculate intersection
            intersection = district.geometry.intersection(buffer_circle)
            intersection_area = intersection.area
            district_area = district.geometry.area
            
            # Calculate percentage
            if district_area > 0:
                overlap_pct = (intersection_area / district_area) * 100
            else:
                overlap_pct = 0
            
            affected_pop = population * (overlap_pct / 100)
            total_affected += affected_pop
            
            affected_districts.append(AffectedDistrict(
                district_name=district.get('name', 'Unknown'),
                state=district.get('state_y', 'Unknown'),
                total_population=population * 1000,  # Convert to people
                affected_population=affected_pop * 1000,  # Convert to people
                overlap_percentage=overlap_pct,
                affected_ratio=overlap_pct / 100
            ))
        
        # Sort by affected population (descending)
        affected_districts.sort(
            key=lambda x: x.affected_population,
            reverse=True
        )
        
        result = {
            'success': True,
            'affected_districts_count': len(affected_districts),
            'total_affected_population': int(total_affected * 1000),
            'total_affected_thousands': round(total_affected, 1),
            'incident_location': {'longitude': longitude, 'latitude': latitude},
            'impact_radius_km': radius_km,
        }
        
        if return_breakdown:
            result['affected_districts'] = [
                asdict(d) for d in affected_districts
            ]
        
        return result
    
    def calculate_for_incident(self, incident: DisasterIncident) -> Dict:
        """
        Calculate affected population for a disaster incident.
        
        Args:
            incident: DisasterIncident object with location and radius
        
        Returns:
            Dictionary with impact assessment results
        """
        result = self.calculate(
            incident.longitude,
            incident.latitude,
            incident.radius_km,
            return_breakdown=True
        )
        
        result['incident'] = {
            'id': incident.incident_id,
            'name': incident.name,
            'type': incident.incident_type,
            'severity': incident.severity,
        }
        
        return result


def calculate_impact(
    longitude: float,
    latitude: float,
    radius_km: float,
    breakdown: bool = True
) -> Dict:
    """
    Convenience function to calculate disaster impact.
    
    Example:
        >>> result = calculate_impact(101.5, 3.03, 15)
        >>> print(f"Affected: {result['total_affected_population']} people")
    """
    calculator = PopulationCalculator()
    return calculator.calculate(longitude, latitude, radius_km, breakdown)


def get_affected_districts(
    longitude: float,
    latitude: float,
    radius_km: float
) -> List[AffectedDistrict]:
    """Get list of affected districts as dataclass objects."""
    result = calculate_impact(longitude, latitude, radius_km)
    if result['affected_districts_count'] == 0:
        return []
    
    return [
        AffectedDistrict(
            district_name=d['district_name'],
            state=d['state'],
            total_population=d['total_population'],
            affected_population=d['affected_population'],
            overlap_percentage=d['overlap_percentage'],
            affected_ratio=d['affected_ratio']
        )
        for d in result['affected_districts']
    ]


# Example usage
if __name__ == "__main__":
    # Example 1: Using the convenience function
    print("=" * 70)
    print("EXAMPLE 1: Direct Function Call")
    print("=" * 70)
    
    result = calculate_impact(101.5, 3.03, 15)
    print(json.dumps(result, indent=2, default=str))
    
    # Example 2: Using the DisasterIncident class
    print("\n" + "=" * 70)
    print("EXAMPLE 2: Using DisasterIncident Class")
    print("=" * 70)
    
    incident = DisasterIncident(
        incident_id="FLOOD-2026-001",
        name="Klang Valley Flood",
        longitude=101.5,
        latitude=3.03,
        radius_km=15,
        incident_type="flood",
        severity="high"
    )
    
    calculator = PopulationCalculator()
    result = calculator.calculate_for_incident(incident)
    print(json.dumps(result, indent=2, default=str))
    
    # Example 3: Get just the affected districts
    print("\n" + "=" * 70)
    print("EXAMPLE 3: Get Affected Districts Only")
    print("=" * 70)
    
    districts = get_affected_districts(101.5, 3.03, 15)
    for i, district in enumerate(districts[:3], 1):
        print(f"{i}. {district.district_name} ({district.state})")
        print(f"   Affected: {district.affected_population:,.0f} people")
        print(f"   Overlap: {district.overlap_percentage:.1f}%")
