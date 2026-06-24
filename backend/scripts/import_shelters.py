"""
Import clean shelter data into PostgreSQL database.
Run after preprocessing: python backend/scripts/preprocess_shelters.py
"""

import csv
import sys
from pathlib import Path
from typing import Dict, List
import logging

from backend.app import db, app
from backend.models.shelter import Shelter

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)


def import_shelters_from_csv(csv_file: str, replace_existing: bool = False) -> int:
    """
    Import shelters from clean CSV into database.
    
    Args:
        csv_file: Path to shelters_clean.csv
        replace_existing: If True, delete all existing shelters first
        
    Returns:
        Number of shelters imported
    """
    
    csv_path = Path(csv_file)
    if not csv_path.exists():
        logger.error(f"CSV file not found: {csv_file}")
        return 0
    
    logger.info(f"Reading {csv_path}...")
    
    with app.app_context():
        # Optional: Clear existing shelters
        if replace_existing:
            logger.warning("Deleting existing shelters...")
            count_before = Shelter.query.count()
            Shelter.query.delete()
            db.session.commit()
            logger.info(f"Deleted {count_before} existing shelters")
        
        # Import from CSV
        imported = 0
        failed = 0
        
        with open(csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            
            for row_num, row in enumerate(reader, 2):  # Start at 2 (skip header)
                try:
                    # Check for duplicate by coordinates
                    existing = Shelter.query.filter(
                        Shelter.latitude.between(float(row['latitude']) - 0.0001, float(row['latitude']) + 0.0001),
                        Shelter.longitude.between(float(row['longitude']) - 0.0001, float(row['longitude']) + 0.0001)
                    ).first()
                    
                    if existing and not replace_existing:
                        # Skip duplicate
                        continue
                    
                    # Create new shelter
                    shelter = Shelter(
                        name=row['name'].strip(),
                        shelter_type=row['shelter_type'].lower(),
                        category=row.get('category', '').strip(),  # Add category
                        latitude=float(row['latitude']),
                        longitude=float(row['longitude']),
                        capacity=int(row['capacity_estimate']),
                        current_occupancy=0,
                        state=row['state'].strip(),
                        district=row['district'].strip(),
                        has_hospital_bed=row['has_hospital_bed'].lower() == 'true',
                        source=row['data_source'].strip(),
                        contact_phone=None,
                        contact_email=None,
                    )
                    
                    db.session.add(shelter)
                    imported += 1
                    
                    # Commit in batches
                    if imported % 100 == 0:
                        db.session.commit()
                        logger.info(f"  Imported {imported} shelters...")
                
                except Exception as e:
                    failed += 1
                    logger.warning(f"Row {row_num}: {e}")
                    db.session.rollback()
        
        # Final commit
        db.session.commit()
        
        # Summary
        logger.info(f"\n{'='*60}")
        logger.info(f"IMPORT COMPLETE")
        logger.info(f"{'='*60}")
        logger.info(f"Successfully imported: {imported}")
        logger.info(f"Failed rows: {failed}")
        logger.info(f"Total shelters in database: {Shelter.query.count()}")
        
        # Show breakdown
        by_type = {}
        by_state = {}
        
        for shelter in Shelter.query.all():
            by_type[shelter.shelter_type] = by_type.get(shelter.shelter_type, 0) + 1
            by_state[shelter.state] = by_state.get(shelter.state, 0) + 1
        
        logger.info(f"\nBy Type:")
        for stype, count in sorted(by_type.items()):
            logger.info(f"  {stype.title()}: {count}")
        
        logger.info(f"\nTop 5 States:")
        for state, count in sorted(by_state.items(), key=lambda x: -x[1])[:5]:
            logger.info(f"  {state}: {count}")
        
        logger.info(f"{'='*60}")
        
        return imported


def verify_database_import() -> bool:
    """Verify shelters are in database."""
    with app.app_context():
        count = Shelter.query.count()
        hospitals = Shelter.query.filter_by(shelter_type='hospital').count()
        clinics = Shelter.query.filter_by(shelter_type='clinic').count()
        
        logger.info(f"\nDatabase Verification:")
        logger.info(f"  Total shelters: {count}")
        logger.info(f"  Hospitals: {hospitals}")
        logger.info(f"  Clinics: {clinics}")
        
        if count > 0:
            logger.info(f"✓ Database import verified!")
            return True
        else:
            logger.warning(f"✗ No shelters found in database")
            return False


if __name__ == '__main__':
    csv_file = Path(__file__).parent.parent.parent / 'datasets' / 'processed' / 'shelters_clean.csv'
    
    # Import with replace flag if provided
    replace = '--replace' in sys.argv
    
    if not csv_file.exists():
        logger.error(f"CSV not found. Run preprocessing first:")
        logger.error(f"  python backend/scripts/preprocess_shelters.py")
        sys.exit(1)
    
    # Import
    count = import_shelters_from_csv(str(csv_file), replace_existing=replace)
    
    # Verify
    verify_database_import()
