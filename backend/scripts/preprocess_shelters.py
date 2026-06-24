"""
Professional Shelter Data Preprocessing Pipeline (v2)
=====================================================

Combines multiple data sources for industrial disaster response:
- Health facilities: hospitals, clinics (from HOTOSM)
- Coordination centers: fire stations, police stations (from OSM)

Creates professional, clean dataset with better filtering categories.
"""

import json
import csv
from pathlib import Path
from typing import List, Dict, Tuple
from collections import defaultdict
import sys
import logging
import math
import re

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)

# State and district standardization
STATE_ALIASES = {
    'W.P. Kuala Lumpur': 'Kuala Lumpur (FT)',
    'WP. Kuala Lumpur': 'Kuala Lumpur (FT)',
    'Labuan': 'Labuan (FT)',
    'W.P. Labuan': 'Labuan (FT)',
}

# Health facilities to include
HEALTH_AMENITIES = {'hospital', 'clinic'}

# Coordination centers to include
COORDINATION_AMENITIES = {'fire_station', 'police_station', 'police'}

# Facilities to EXCLUDE (even if present)
EXCLUDED_AMENITIES = {
    'pharmacy', 'dentist', 'dentistry', 'dental',
    'optometrist', 'optometry', 'eye_care',
    'physiotherapist', 'rehabilitation',
    'dialysis', 'haemodialysis', 'hemodialysis',
    'alternative', 'massage', 'beauty',
    'hair', 'salon',
    'social_facility',
}

# Shelter type categories (for better UI filtering)
SHELTER_CATEGORIES = {
    'hospital': 'Medical - Hospital',
    'clinic': 'Medical - Clinic',
    'fire_station': 'Coordination - Fire Station',
    'police_station': 'Coordination - Police Station',
}


class ProfessionalShelterProcessor:
    """Multi-source shelter preprocessor with category support."""
    
    def __init__(self, 
                 health_geojson: str, 
                 facilities_geojson: str,
                 output_csv: str):
        self.health_geojson = health_geojson
        self.facilities_geojson = facilities_geojson
        self.output_csv = output_csv
        self.shelters: List[Dict] = []
        self.stats = {
            'health_loaded': 0,
            'facilities_loaded': 0,
            'non_medical_filtered': 0,
            'coordination_extracted': 0,
            'duplicates_removed': 0,
            'invalid_coords': 0,
            'spatial_enriched': 0,
        }
        self.boundaries = None
    
    def normalize_state(self, state: str) -> str:
        """Normalize state name."""
        if not state:
            return 'Unknown'
        state = state.strip()
        return STATE_ALIASES.get(state, state)
    
    def normalize_district(self, district: str, state: str) -> str:
        """Normalize district name."""
        if not district:
            return state
        return district.strip()
    
    def distance_km(self, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """Calculate distance in km using Haversine formula."""
        R = 6371  # Earth radius in km
        
        lat1_rad = math.radians(lat1)
        lat2_rad = math.radians(lat2)
        delta_lat = math.radians(lat2 - lat1)
        delta_lon = math.radians(lon2 - lon1)
        
        a = math.sin(delta_lat/2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lon/2)**2
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
        
        return R * c

    def normalize_name(self, name: str) -> str:
        """Normalize facility names for duplicate checks."""
        normalized = (name or '').lower().strip()
        normalized = re.sub(r'\b(sdn|bhd|klinik|clinic|hospital|balai|polis|bomba)\b', '', normalized)
        normalized = re.sub(r'[^a-z0-9]+', ' ', normalized)
        return re.sub(r'\s+', ' ', normalized).strip()

    def load_boundaries(self):
        """Load Malaysia district boundaries for state/district enrichment."""
        if self.boundaries is not None:
            return self.boundaries

        try:
            import geopandas as gpd

            root = Path(__file__).resolve().parents[2]
            boundary_file = root / 'data' / 'malaysia_population_map.geojson'
            if not boundary_file.exists():
                boundary_file = root / 'datasets' / 'raw' / 'malaysia.district.geojson'

            boundaries = gpd.read_file(boundary_file).to_crs('EPSG:4326')
            boundaries['_district_name'] = boundaries.apply(
                lambda row: row.get('district') or row.get('name') or 'Unknown',
                axis=1,
            )
            boundaries['_state_name'] = boundaries.apply(
                lambda row: row.get('state_y') or row.get('state') or row.get('state_x') or 'Unknown',
                axis=1,
            )
            self.boundaries = boundaries[['_district_name', '_state_name', 'geometry']]
            logger.info(f"Loaded {len(self.boundaries)} district boundaries for spatial enrichment")
        except Exception as exc:
            logger.warning(f"District boundary enrichment unavailable: {exc}")
            self.boundaries = None

        return self.boundaries

    def enrich_location_fields(self, shelters: List[Dict]) -> List[Dict]:
        """Fill missing/unknown state and district using district polygons."""
        boundaries = self.load_boundaries()
        if boundaries is None or not shelters:
            return shelters

        try:
            import geopandas as gpd
            import pandas as pd
            from shapely.geometry import Point

            df = pd.DataFrame(shelters)
            geometry = [Point(row.longitude, row.latitude) for row in df.itertuples()]
            points = gpd.GeoDataFrame(df, geometry=geometry, crs='EPSG:4326')
            joined = gpd.sjoin(points, boundaries, how='left', predicate='within')

            enriched = []
            for _, row in joined.iterrows():
                shelter = row.drop(labels=['geometry', 'index_right'], errors='ignore').to_dict()
                boundary_state = row.get('_state_name')
                boundary_district = row.get('_district_name')
                current_state = str(shelter.get('state') or '').strip()
                current_district = str(shelter.get('district') or '').strip()

                if boundary_state and current_state.lower() in {'', 'unknown', 'nan'}:
                    shelter['state'] = self.normalize_state(str(boundary_state))
                    self.stats['spatial_enriched'] += 1
                if boundary_district and current_district.lower() in {'', 'unknown', 'nan'}:
                    shelter['district'] = self.normalize_district(str(boundary_district), shelter.get('state'))

                shelter.pop('_state_name', None)
                shelter.pop('_district_name', None)
                enriched.append(shelter)

            return enriched
        except Exception as exc:
            logger.warning(f"Failed to enrich shelter locations spatially: {exc}")
            return shelters
    
    def load_health_facilities(self) -> List[Dict]:
        """Load hospitals and clinics from HOTOSM GeoJSON."""
        logger.info(f"Loading health facilities from {self.health_geojson}...")
        
        try:
            with open(self.health_geojson, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            features = data.get('features', [])
            logger.info(f"  Loaded {len(features)} raw health facilities")
            
            valid_shelters = []
            
            for feature in features:
                props = feature.get('properties', {})
                geometry = feature.get('geometry', {})
                coords = geometry.get('coordinates', [])
                
                # Extract amenity type
                amenity = (props.get('amenity') or props.get('healthcare') or '').lower().strip()
                
                # Filter: only hospitals & clinics
                if amenity not in HEALTH_AMENITIES:
                    self.stats['non_medical_filtered'] += 1
                    continue
                
                # Validate coordinates
                if len(coords) < 2 or not all(isinstance(c, (int, float)) for c in coords[:2]):
                    self.stats['invalid_coords'] += 1
                    continue
                
                # Extract data
                name = (props.get('name') or props.get('name_en') or 'Unnamed')
                name = name.strip() if isinstance(name, str) else 'Unnamed'
                
                state = self.normalize_state(props.get('state'))
                district = self.normalize_district(props.get('district'), state)
                
                shelter = {
                    'name': name,
                    'shelter_type': amenity,
                    'category': SHELTER_CATEGORIES.get(amenity),
                    'state': state,
                    'district': district,
                    'latitude': float(coords[1]),
                    'longitude': float(coords[0]),
                    'operator_type': (props.get('operator_type') or 'unknown').lower(),
                    'has_hospital_bed': amenity == 'hospital',
                    'capacity_estimate': props.get('capacity_persons') or (100 if amenity == 'clinic' else 500),
                    'data_source': props.get('data_source', 'HOTOSM'),
                }
                
                valid_shelters.append(shelter)
                self.stats['health_loaded'] += 1
            
            logger.info(f"  ✓ Extracted {self.stats['health_loaded']} valid health facilities")
            return valid_shelters
        
        except Exception as e:
            logger.error(f"Failed to load health facilities: {e}")
            return []
    
    def load_coordination_centers(self) -> List[Dict]:
        """Load fire & police stations from OSM GeoJSON."""
        logger.info(f"Loading coordination centers from {self.facilities_geojson}...")
        
        try:
            with open(self.facilities_geojson, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            features = data.get('features', [])
            logger.info(f"  Loaded {len(features)} raw OSM facilities")
            
            valid_shelters = []
            
            for feature in features:
                props = feature.get('properties', {})
                geometry = feature.get('geometry', {})
                coords = geometry.get('coordinates', [])
                
                # Check for coordination center amenities
                amenity = (props.get('amenity') or props.get('emergency') or '').lower().strip()
                
                # Map amenity to shelter type
                if amenity == 'fire_station':
                    shelter_type = 'fire_station'
                elif amenity in {'police_station', 'police'}:
                    shelter_type = 'police_station'
                else:
                    continue  # Skip non-coordination
                
                # Validate coordinates
                if len(coords) < 2 or not all(isinstance(c, (int, float)) for c in coords[:2]):
                    self.stats['invalid_coords'] += 1
                    continue
                
                # Extract data
                name = (props.get('name') or props.get('name:en') or 'Unnamed')
                name = name.strip() if isinstance(name, str) else 'Unnamed'
                
                state = self.normalize_state(props.get('state'))
                district = self.normalize_district(props.get('district'), state)
                
                shelter = {
                    'name': name,
                    'shelter_type': shelter_type,
                    'category': SHELTER_CATEGORIES.get(shelter_type),
                    'state': state,
                    'district': district,
                    'latitude': float(coords[1]),
                    'longitude': float(coords[0]),
                    'operator_type': 'government',  # Police/Fire are always government
                    'has_hospital_bed': False,
                    'capacity_estimate': 200,  # Default coordination center capacity
                    'data_source': 'OSM',
                }
                
                valid_shelters.append(shelter)
                self.stats['coordination_extracted'] += 1
            
            logger.info(f"  ✓ Extracted {self.stats['coordination_extracted']} coordination centers")
            return valid_shelters
        
        except Exception as e:
            logger.warning(f"Could not load coordination centers (optional): {e}")
            return []
    
    def is_duplicate(self, candidate: Dict, existing: Dict, threshold_km: float) -> bool:
        """Return True only for likely duplicate records, not nearby distinct facilities."""
        distance = self.distance_km(
            candidate['latitude'],
            candidate['longitude'],
            existing['latitude'],
            existing['longitude'],
        )
        if distance > threshold_km:
            return False

        same_type = candidate['shelter_type'] == existing['shelter_type']
        same_name = self.normalize_name(candidate['name']) == self.normalize_name(existing['name'])
        unnamed = candidate['name'].lower() == 'unnamed' or existing['name'].lower() == 'unnamed'
        exact_location = distance <= 0.03

        return same_type and (same_name or unnamed or exact_location)

    def deduplicate(self, shelters: List[Dict], threshold_km: float = 0.3) -> List[Dict]:
        """Remove true duplicates while preserving nearby police/fire/medical facilities."""
        logger.info(f"Deduplicating shelters (threshold: {threshold_km} km)...")
        
        location_bins = defaultdict(list)
        
        for shelter in shelters:
            # Spatial bin (0.01 degree ≈ 1 km)
            bin_key = (
                round(shelter['latitude'], 2),
                round(shelter['longitude'], 2)
            )
            location_bins[bin_key].append(shelter)
        
        deduplicated = []
        
        for bin_key, bin_shelters in location_bins.items():
            bin_shelters.sort(key=lambda s: (
                s['name'].lower() == 'unnamed',
                -(s['operator_type'] == 'government'),
                -len(s['name']),
            ))

            kept_in_bin = []
            for shelter in bin_shelters:
                if any(self.is_duplicate(shelter, existing, threshold_km) for existing in kept_in_bin):
                    self.stats['duplicates_removed'] += 1
                    continue
                kept_in_bin.append(shelter)

            deduplicated.extend(kept_in_bin)
        
        logger.info(f"After dedup: {len(deduplicated)} shelters (removed {self.stats['duplicates_removed']} duplicates)")
        return deduplicated
    
    def sort_and_group(self, shelters: List[Dict]) -> List[Dict]:
        """Sort by state, district, category for professional organization."""
        return sorted(shelters, key=lambda s: (
            s['state'], 
            s['district'], 
            list(SHELTER_CATEGORIES.keys()).index(s['shelter_type']),
            s['name']
        ))
    
    def write_csv(self, shelters: List[Dict]) -> None:
        """Write clean shelters to CSV with professional columns."""
        logger.info(f"Writing {len(shelters)} shelters to {self.output_csv}...")
        
        fieldnames = [
            'id',
            'name',
            'shelter_type',
            'category',
            'state',
            'district',
            'latitude',
            'longitude',
            'operator_type',
            'has_hospital_bed',
            'capacity_estimate',
            'data_source',
        ]
        
        try:
            with open(self.output_csv, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                
                for idx, shelter in enumerate(shelters, 1):
                    row = shelter.copy()
                    row['id'] = idx
                    writer.writerow(row)
            
            logger.info(f"✓ Wrote {len(shelters)} shelters")
        except Exception as e:
            logger.error(f"Failed to write CSV: {e}")
            sys.exit(1)
    
    def generate_summary(self, shelters: List[Dict]) -> None:
        """Print comprehensive summary."""
        logger.info("\n" + "="*70)
        logger.info("PROFESSIONAL SHELTER DATASET SUMMARY")
        logger.info("="*70)
        
        # By category
        by_category = defaultdict(int)
        for s in shelters:
            by_category[s['category']] += 1
        
        logger.info("\nBy Category (Professional):")
        for cat in ['Medical - Hospital', 'Medical - Clinic', 'Coordination - Fire Station', 'Coordination - Police Station']:
            count = by_category.get(cat, 0)
            if count > 0:
                logger.info(f"  🏥 {cat}: {count}")
        
        # By state
        by_state = defaultdict(int)
        for s in shelters:
            by_state[s['state']] += 1
        
        logger.info("\nTop 10 States by Coverage:")
        for state, count in sorted(by_state.items(), key=lambda x: -x[1])[:10]:
            logger.info(f"  {state}: {count}")
        
        # Statistics
        logger.info("\nProcessing Statistics:")
        logger.info(f"  Health facilities loaded: {self.stats['health_loaded']}")
        logger.info(f"  Coordination centers extracted: {self.stats['coordination_extracted']}")
        logger.info(f"  Non-medical filtered: {self.stats['non_medical_filtered']}")
        logger.info(f"  Invalid coordinates: {self.stats['invalid_coords']}")
        logger.info(f"  Spatial location enrichments: {self.stats['spatial_enriched']}")
        logger.info(f"  Duplicates removed: {self.stats['duplicates_removed']}")
        
        capacity = sum(s.get('capacity_estimate', 0) for s in shelters)
        logger.info(f"\nTotal Estimated Capacity: {capacity:,} persons")
        
        logger.info("\n" + "="*70)
    
    def process(self) -> None:
        """Run complete pipeline."""
        logger.info("Starting professional shelter preprocessing...\n")
        
        # Load from both sources
        health_shelters = self.load_health_facilities()
        coord_shelters = self.load_coordination_centers()
        
        # Combine
        all_shelters = health_shelters + coord_shelters
        logger.info(f"\nCombined: {len(all_shelters)} total shelters")

        # Fill missing state/district from Malaysia district polygons.
        all_shelters = self.enrich_location_fields(all_shelters)
        
        # Deduplicate
        shelters = self.deduplicate(all_shelters)
        
        # Sort professionally
        shelters = self.sort_and_group(shelters)
        
        # Write
        self.write_csv(shelters)
        
        # Summary
        self.generate_summary(shelters)
        
        logger.info("\n✓ Preprocessing complete!")


def main():
    """Main entry point."""
    root = Path(__file__).parent.parent.parent
    health_file = root / 'datasets' / 'raw' / 'hotosm_health_facilities.geojson'
    facilities_file = root / 'datasets' / 'raw' / 'osm_facilities_raw.geojson'
    output_file = root / 'datasets' / 'processed' / 'shelters_clean.csv'
    
    for f in [health_file, facilities_file]:
        if not f.exists():
            logger.error(f"Input file not found: {f}")
            return
    
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    processor = ProfessionalShelterProcessor(
        str(health_file),
        str(facilities_file),
        str(output_file)
    )
    processor.process()


if __name__ == '__main__':
    main()
