#!/usr/bin/env python
"""
Load shelter data from CSV file into PostgreSQL database.

Usage:
    python -m backend.scripts.load_shelter_data data/shelters/shelter_template.csv
"""

import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from backend.app import app
from backend.models.user import db
from backend.models.shelter import Shelter


def load_shelters_from_csv(csv_path):
    """
    Load shelters from CSV file into database.
    
    CSV columns:
    name, shelter_type, address, state, district, latitude, longitude, capacity,
    has_hospital_bed, hospital_bed_count, has_icu, has_toxicology_lab,
    has_decontamination_facility, has_security, is_coordination_center,
    contact_phone, manager_name, source
    """
    
    if not Path(csv_path).exists():
        print(f"❌ File not found: {csv_path}")
        return False
    
    print(f"📂 Loading shelters from: {csv_path}")
    
    # Read CSV
    df = pd.read_csv(csv_path)
    print(f"📊 Found {len(df)} shelter records in CSV")
    
    with app.app_context():
        added = 0
        updated = 0
        skipped = 0
        
        for idx, row in df.iterrows():
            try:
                # Check if shelter already exists
                shelter = Shelter.query.filter_by(
                    name=row['name'],
                    state=row['state']
                ).first()
                
                shelter_data = {
                    'name': row['name'],
                    'shelter_type': row['shelter_type'],
                    'address': row['address'],
                    'latitude': float(row['latitude']),
                    'longitude': float(row['longitude']),
                    'capacity': int(row['capacity']),
                    'state': row['state'],
                    'district': row['district'],
                    'has_hospital_bed': row['has_hospital_bed'].lower() == 'true',
                    'hospital_bed_count': int(row.get('hospital_bed_count', 0)) or 0,
                    'has_icu': row.get('has_icu', 'False').lower() == 'true',
                    'has_toxicology_lab': row.get('has_toxicology_lab', 'False').lower() == 'true',
                    'has_decontamination_facility': row.get('has_decontamination_facility', 'False').lower() == 'true',
                    'has_security': row.get('has_security', 'False').lower() == 'true',
                    'is_coordination_center': row.get('is_coordination_center', 'False').lower() == 'true',
                    'contact_phone': row.get('contact_phone', ''),
                    'manager_name': row.get('manager_name', ''),
                    'source': row.get('source', 'Manual Entry'),
                }
                
                if shelter is None:
                    # Create new
                    shelter = Shelter(**shelter_data)
                    db.session.add(shelter)
                    added += 1
                    print(f"  ✓ Added: {row['name']} ({row['shelter_type']})")
                else:
                    # Update existing
                    for key, value in shelter_data.items():
                        setattr(shelter, key, value)
                    updated += 1
                    print(f"  ↻ Updated: {row['name']}")
                    
            except Exception as e:
                skipped += 1
                print(f"  ❌ Skipped row {idx + 1}: {str(e)}")
                continue
        
        db.session.commit()
        
        print(f"\n✅ Load complete!")
        print(f"   Added: {added} | Updated: {updated} | Skipped: {skipped}")
        
        return True


def main():
    if len(sys.argv) < 2:
        csv_file = 'data/shelters/shelter_template.csv'
        print(f"ℹ️  Using default: {csv_file}")
    else:
        csv_file = sys.argv[1]
    
    success = load_shelters_from_csv(csv_file)
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
