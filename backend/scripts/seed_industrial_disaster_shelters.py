"""
Seed realistic shelters for industrial disaster response in Malaysia.
Focus on medical facilities, emergency centers, and large capacity facilities.
NOT schools - those are for natural disasters.
"""

import sys
from pathlib import Path
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from backend.app import app
from backend.models.user import db
from backend.models.shelter import Shelter


def ensure_shelter(data):
    """Insert shelter if not exists."""
    shelter = Shelter.query.filter_by(
        name=data["name"],
        state=data["state"]
    ).first()
    
    if shelter is None:
        shelter = Shelter(**data)
        db.session.add(shelter)
        db.session.flush()
        print(f"✓ Created: {data['name']} ({data['shelter_type']}) in {data['state']}")
        return shelter
    else:
        print(f"✓ Already exists: {data['name']}")
        return shelter


def seed_melaka_shelters():
    """Seed shelters in Melaka state."""
    
    melaka_shelters = [
        # Priority 1: Hospitals
        {
            "name": "Melaka Hospital (Hospital Melaka)",
            "shelter_type": "hospital",
            "address": "Jalan Merdeka, 75000 Melaka",
            "latitude": 2.1896,
            "longitude": 102.6480,
            "capacity": 800,
            "current_occupancy": 150,
            "facilities": "medical,food,water,security,wifi,ambulance,emergency_response",
            "has_hospital_bed": True,
            "hospital_bed_count": 450,
            "has_icu": True,
            "has_toxicology_lab": True,
            "has_decontamination_facility": False,
            "has_security": True,
            "is_coordination_center": True,
            "contact_phone": "+60-6-289-3333",
            "contact_email": "hmelaka@moh.gov.my",
            "manager_name": "Dr. Ahmad Bin Zainal",
            "state": "Melaka",
            "district": "Melaka Tengah",
            "source": "MOH Malaysia",
            "source_url": "https://www.moh.gov.my"
        },
        
        # Clinics
        {
            "name": "Clinic Bandaraya Melaka",
            "shelter_type": "clinic",
            "address": "Jalan Sultan Ibrahim, 75000 Melaka",
            "latitude": 2.1900,
            "longitude": 102.6470,
            "capacity": 150,
            "current_occupancy": 20,
            "facilities": "medical,food,water,wifi",
            "has_hospital_bed": False,
            "has_icu": False,
            "has_toxicology_lab": False,
            "has_decontamination_facility": False,
            "has_security": False,
            "is_coordination_center": False,
            "contact_phone": "+60-6-282-3000",
            "contact_email": "clinic.bandaraya@moh.gov.my",
            "manager_name": "Nurse Siti Fatimah",
            "state": "Melaka",
            "district": "Melaka Tengah",
            "source": "MOH Malaysia",
            "source_url": "https://www.moh.gov.my"
        },
        
        # Emergency Services
        {
            "name": "Melaka Fire Station (Bomba Melaka)",
            "shelter_type": "fire_station",
            "address": "Jalan Tun Razak, 75000 Melaka",
            "latitude": 2.1920,
            "longitude": 102.6500,
            "capacity": 300,
            "current_occupancy": 50,
            "facilities": "security,water,food,wifi,emergency_response,coordination",
            "has_hospital_bed": False,
            "has_security": True,
            "is_coordination_center": True,
            "contact_phone": "+60-6-282-2999",
            "contact_email": "bomba.melaka@bomba.gov.my",
            "manager_name": "Kapten Ahmad Azmi",
            "state": "Melaka",
            "district": "Melaka Tengah",
            "source": "Bomba Malaysia",
            "source_url": "https://www.bomba.gov.my"
        },
        
        {
            "name": "Melaka Police Headquarters",
            "shelter_type": "police_station",
            "address": "Jalan Bukit Melaka, 75000 Melaka",
            "latitude": 2.1850,
            "longitude": 102.6520,
            "capacity": 400,
            "current_occupancy": 100,
            "facilities": "security,water,food,wifi,communication,coordination",
            "has_security": True,
            "is_coordination_center": True,
            "contact_phone": "+60-6-281-0000",
            "contact_email": "polis.melaka@polis.gov.my",
            "manager_name": "DSP Mohd Azlan",
            "state": "Melaka",
            "district": "Melaka Tengah",
            "source": "Polis Diraja Malaysia",
            "source_url": "https://www.polis.gov.my"
        },
        
        # Large Capacity Facilities
        {
            "name": "Melaka Sports Complex (Kompleks Sukan Melaka)",
            "shelter_type": "stadium",
            "address": "Jalan Kerja Raya Utama, Melaka",
            "latitude": 2.2050,
            "longitude": 102.6300,
            "capacity": 2000,
            "current_occupancy": 0,
            "facilities": "water,food,wifi,medical_support,security",
            "has_hospital_bed": False,
            "has_security": True,
            "is_coordination_center": False,
            "contact_phone": "+60-6-231-8888",
            "contact_email": "kompleks.sukan@melaka.gov.my",
            "manager_name": "Mr. Lim Seng Kong",
            "state": "Melaka",
            "district": "Melaka Tengah",
            "source": "Melaka State Government",
            "source_url": "https://www.melaka.gov.my"
        },
        
        # Hotels (Temporary Accommodation)
        {
            "name": "The Majestic Melaka Hotel",
            "shelter_type": "hotel",
            "address": "Jalan Bunga Raya, 75000 Melaka",
            "latitude": 2.1950,
            "longitude": 102.6450,
            "capacity": 500,
            "current_occupancy": 200,
            "facilities": "food,water,wifi,security,medical_support,accommodation",
            "has_security": True,
            "contact_phone": "+60-6-288-8888",
            "contact_email": "info@majesticmelaka.com",
            "manager_name": "Mr. Wong Chee Kong",
            "state": "Melaka",
            "district": "Melaka Tengah",
            "source": "GoogleMaps/Manual Entry",
            "source_url": "https://www.majesticmelaka.com"
        },
        
        # Community Centers
        {
            "name": "Melaka Community Center (Pusat Komuniti Melaka)",
            "shelter_type": "community_center",
            "address": "Jalan Sentosa, 75450 Melaka",
            "latitude": 2.2100,
            "longitude": 102.6350,
            "capacity": 800,
            "current_occupancy": 0,
            "facilities": "water,food,wifi,security,coordination",
            "has_security": True,
            "is_coordination_center": True,
            "contact_phone": "+60-6-234-5000",
            "contact_email": "pusat.komuniti@melaka.gov.my",
            "manager_name": "Puan Zuraidah Binti Hassan",
            "state": "Melaka",
            "district": "Melaka Tengah",
            "source": "Melaka Local Government",
            "source_url": "https://www.melaka.gov.my"
        },
    ]
    
    for shelter_data in melaka_shelters:
        ensure_shelter(shelter_data)


def seed_johor_shelters():
    """Seed shelters in Johor state (near industrial zones)."""
    
    johor_shelters = [
        {
            "name": "Johor Bahru Hospital",
            "shelter_type": "hospital",
            "address": "Jalan Abdul Rahman, 80100 Johor Bahru",
            "latitude": 1.4927,
            "longitude": 103.7453,
            "capacity": 1000,
            "current_occupancy": 300,
            "facilities": "medical,food,water,security,wifi,ambulance,emergency_response",
            "has_hospital_bed": True,
            "hospital_bed_count": 600,
            "has_icu": True,
            "has_toxicology_lab": True,
            "has_decontamination_facility": True,
            "has_security": True,
            "is_coordination_center": True,
            "contact_phone": "+60-7-224-9000",
            "contact_email": "hjb@moh.gov.my",
            "manager_name": "Dr. Zakaria Bin Mohd",
            "state": "Johor",
            "district": "Johor Bahru",
            "source": "MOH Malaysia",
            "source_url": "https://www.moh.gov.my"
        },
        
        {
            "name": "Johor Bahru Fire Station",
            "shelter_type": "fire_station",
            "address": "Jalan Segget, 80000 Johor Bahru",
            "latitude": 1.4900,
            "longitude": 103.7400,
            "capacity": 350,
            "current_occupancy": 70,
            "facilities": "security,water,food,wifi,emergency_response,coordination",
            "has_security": True,
            "is_coordination_center": True,
            "contact_phone": "+60-7-222-5000",
            "contact_email": "bomba.jb@bomba.gov.my",
            "manager_name": "Kapten Suhaimi Ahmad",
            "state": "Johor",
            "district": "Johor Bahru",
            "source": "Bomba Malaysia",
            "source_url": "https://www.bomba.gov.my"
        },
        
        {
            "name": "Johor Bahru Stadium",
            "shelter_type": "stadium",
            "address": "Jalan Dato Ibrahim, 80000 Johor Bahru",
            "latitude": 1.4850,
            "longitude": 103.7380,
            "capacity": 3000,
            "current_occupancy": 0,
            "facilities": "water,food,wifi,medical_support,security,accommodation",
            "has_security": True,
            "contact_phone": "+60-7-223-6111",
            "contact_email": "stadium.jb@jbcc.gov.my",
            "manager_name": "Encik Rashid bin Yusuf",
            "state": "Johor",
            "district": "Johor Bahru",
            "source": "Johor Local Government",
            "source_url": "https://www.johor.gov.my"
        },
    ]
    
    for shelter_data in johor_shelters:
        ensure_shelter(shelter_data)


def seed_selangor_shelters():
    """Seed shelters in Selangor state (highly industrialized)."""
    
    selangor_shelters = [
        {
            "name": "Sungai Petani Medical Center",
            "shelter_type": "hospital",
            "address": "Persiaran Kota, 40000 Shah Alam",
            "latitude": 3.0673,
            "longitude": 101.5218,
            "capacity": 1200,
            "current_occupancy": 400,
            "facilities": "medical,food,water,security,wifi,ambulance,emergency_response,decontamination",
            "has_hospital_bed": True,
            "hospital_bed_count": 700,
            "has_icu": True,
            "has_toxicology_lab": True,
            "has_decontamination_facility": True,
            "has_security": True,
            "is_coordination_center": True,
            "contact_phone": "+60-3-5519-2000",
            "contact_email": "spm@moh.gov.my",
            "manager_name": "Dr. Koh Mei Ling",
            "state": "Selangor",
            "district": "Shah Alam",
            "source": "MOH Malaysia",
            "source_url": "https://www.moh.gov.my"
        },
        
        {
            "name": "Shah Alam Fire & Rescue Station",
            "shelter_type": "fire_station",
            "address": "Jalan Tengku Ampuan, 40000 Shah Alam",
            "latitude": 3.0700,
            "longitude": 101.5200,
            "capacity": 400,
            "current_occupancy": 80,
            "facilities": "security,water,food,wifi,emergency_response,coordination,hazmat_support",
            "has_security": True,
            "is_coordination_center": True,
            "contact_phone": "+60-3-5520-3333",
            "contact_email": "bomba.sha@bomba.gov.my",
            "manager_name": "Kapten Jamal Siddiq",
            "state": "Selangor",
            "district": "Shah Alam",
            "source": "Bomba Malaysia",
            "source_url": "https://www.bomba.gov.my"
        },
        
        {
            "name": "Cyberjaya Convention Center",
            "shelter_type": "community_center",
            "address": "Jalan Impact, 63000 Cyberjaya",
            "latitude": 2.9264,
            "longitude": 101.6964,
            "capacity": 2500,
            "current_occupancy": 0,
            "facilities": "water,food,wifi,medical_support,security,coordination",
            "has_security": True,
            "is_coordination_center": True,
            "contact_phone": "+60-3-8312-3000",
            "contact_email": "info@cyberjayacc.gov.my",
            "manager_name": "Ms. Nurul Amirah",
            "state": "Selangor",
            "district": "Cyberjaya",
            "source": "Cyberjaya Management",
            "source_url": "https://www.cyberjaya.gov.my"
        },
    ]
    
    for shelter_data in selangor_shelters:
        ensure_shelter(shelter_data)


def main():
    """Main seeding function."""
    with app.app_context():
        print("\n=== Seeding Industrial Disaster Shelters ===\n")
        
        print("📍 Melaka Shelters:")
        seed_melaka_shelters()
        
        print("\n📍 Johor Shelters:")
        seed_johor_shelters()
        
        print("\n📍 Selangor Shelters:")
        seed_selangor_shelters()
        
        db.session.commit()
        print("\n✅ All shelters seeded successfully!")
        
        # Summary
        total_shelters = Shelter.query.count()
        total_capacity = db.session.query(db.func.sum(Shelter.capacity)).scalar() or 0
        hospitals = Shelter.query.filter_by(shelter_type='hospital').count()
        clinics = Shelter.query.filter_by(shelter_type='clinic').count()
        emergency = Shelter.query.filter(
            Shelter.shelter_type.in_(['fire_station', 'police_station'])
        ).count()
        
        print(f"\n📊 Summary:")
        print(f"   Total Shelters: {total_shelters}")
        print(f"   Total Capacity: {total_capacity:,}")
        print(f"   Hospitals: {hospitals}")
        print(f"   Clinics: {clinics}")
        print(f"   Emergency Centers: {emergency}")


if __name__ == '__main__':
    main()
