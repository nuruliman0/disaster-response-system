"""
import_shelters_to_db.py
------------------------
Imports the cleaned shelter CSV into the PostgreSQL
shelters table. Skips records already present (by name + lat + lon).

Usage:
    venv/bin/python -m backend.scripts.import_shelters_to_db
    venv/bin/python -m backend.scripts.import_shelters_to_db --clear  # wipe existing first
"""

import sys
import math
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CLEAN_CSV_PATH = ROOT / "datasets" / "processed" / "shelters_clean.csv"
LEGACY_CSV_PATH = ROOT / "datasets" / "processed" / "shelter_candidates.csv"
CSV_PATH = CLEAN_CSV_PATH if CLEAN_CSV_PATH.exists() else LEGACY_CSV_PATH

# ── Capacity proxy → realistic persons ────────────────────────────────────────
CAPACITY_BY_TYPE = {
    "hospital":         500,
    "clinic":            80,
    "pharmacy":          30,
    "health_facility":   60,
    "occupational_health": 40,
    "police_station":   200,
    "fire_station":     150,
    "military_barracks":400,
    "civil_defence":    120,
    "hotel":            250,
    "motel":             80,
    "community_centre": 300,
    "stadium":         3000,
    "sports_centre":    500,
    "university":      1000,
    "college":          500,
    "convention_centre":800,
    "mosque":           400,
    "temple":           200,
    "church":           200,
    "government_office":150,
    "warehouse":        200,
}

# Map shelter_category → shelter_type (to match existing DB values)
TYPE_MAP = {
    "health_facility":   "clinic",
    "occupational_health": "clinic",
    "community_centre":  "community_center",
    "sports_centre":     "stadium",
    "convention_centre": "university",
    "mosque":            "religious_building",
    "temple":            "religious_building",
    "church":            "religious_building",
    "government_office": "government_office",
    "military_barracks": "military_barracks",
    "civil_defence":     "government_office",
    "motel":             "hotel",
    "college":           "university",
}

# Facilities by category
FACILITIES_BY_TYPE = {
    "hospital":         "medical,food,water,security,decontamination,wifi",
    "clinic":           "medical,food,water",
    "pharmacy":         "medical",
    "police_station":   "security,food,water,wifi",
    "fire_station":     "security,food,water,decontamination",
    "military_barracks":"security,food,water,wifi",
    "hotel":            "food,water,wifi",
    "stadium":          "food,water,security",
    "community_centre": "food,water",
    "university":       "food,water,wifi",
    "mosque":           "food,water",
    "warehouse":        "food,water",
}

# OSM bbox → state assignment (for records without state)
def infer_state_from_coords(lat: float, lon: float) -> str:
    """Simple bounding-box based state inference for Malaysia."""
    # W.P. Kuala Lumpur
    if 3.05 <= lat <= 3.25 and 101.60 <= lon <= 101.80:
        return "W.P. Kuala Lumpur"
    # W.P. Putrajaya
    if 2.88 <= lat <= 2.98 and 101.65 <= lon <= 101.75:
        return "W.P. Putrajaya"
    # Selangor (rough)
    if 2.5 <= lat <= 4.0 and 101.0 <= lon <= 102.0:
        return "Selangor"
    return ""


def run_import(clear_existing: bool = False):
    # Import Flask app inside function to avoid circular imports
    import os, sys
    sys.path.insert(0, str(ROOT))
    from backend.app import app
    from backend.models.user import db
    from backend.models.shelter import Shelter

    if not CSV_PATH.exists():
        print(f"❌  CSV not found: {CSV_PATH}")
        print("    Run: venv/bin/python -m backend.scripts.preprocess_facilities")
        sys.exit(1)

    df = pd.read_csv(CSV_PATH)
    print(f"📂  Loaded {len(df)} rows from {CSV_PATH.name}")

    with app.app_context():
        if clear_existing:
            deleted = Shelter.query.count()
            Shelter.query.delete()
            db.session.commit()
            print(f"🗑️   Cleared {deleted} existing shelters")

        existing_by_key = {}
        for s in Shelter.query.all():
            key = (s.name or "", round(s.latitude or 0, 4), round(s.longitude or 0, 4))
            existing_by_key[key] = s
        print(f"   Existing in DB: {len(existing_by_key)}")

        added = skipped = updated = errors = 0
        batch = []

        for _, row in df.iterrows():
            try:
                lat = float(row["latitude"] if "latitude" in row else row["lat"])
                lon = float(row["longitude"] if "longitude" in row else row["lon"])
                name = str(row.get("name", "") or "").strip()
                if not name:
                    raw_category = row.get("shelter_category", row.get("shelter_type", "shelter"))
                    name = f"{str(raw_category).replace('_', ' ').title()} ({lat:.4f},{lon:.4f})"

                cat = str(row.get("shelter_category", row.get("shelter_type", "health_facility")))
                shelter_type = TYPE_MAP.get(cat, cat)

                # State / district
                raw_state = str(row.get("state", "") or "").strip()
                state = raw_state if raw_state and raw_state.lower() != "nan" else infer_state_from_coords(lat, lon)
                raw_district = str(row.get("district", row.get("city", "")) or "").strip()
                district = raw_district if raw_district and raw_district.lower() != "nan" else ""

                raw_capacity = row.get("capacity_estimate", row.get("capacity", ""))
                try:
                    capacity = int(float(raw_capacity))
                except (TypeError, ValueError):
                    capacity = CAPACITY_BY_TYPE.get(cat, 100)
                facilities = FACILITIES_BY_TYPE.get(cat, "food,water")

                is_hospital = cat == "hospital"
                is_emergency = cat in ("fire_station", "police_station", "military_barracks", "civil_defence")

                key = (name, round(lat, 4), round(lon, 4))
                existing = existing_by_key.get(key)
                if existing is True:
                    skipped += 1
                    continue
                if existing:
                    before = (
                        existing.state,
                        existing.district,
                        existing.category,
                        existing.capacity,
                        existing.source,
                    )
                    existing.state = state[:100] if state else existing.state
                    existing.district = district[:100] if district else existing.district
                    existing.category = str(row.get("category", ""))[:50] or existing.category
                    existing.capacity = capacity or existing.capacity
                    existing.source = str(row.get("data_source", existing.source or "OSM"))[:100]
                    existing.shelter_type = shelter_type or existing.shelter_type
                    existing.has_hospital_bed = is_hospital
                    existing.hospital_bed_count = int(capacity * 0.4) if is_hospital else existing.hospital_bed_count
                    existing.has_icu = is_hospital
                    existing.has_toxicology_lab = is_hospital
                    existing.has_decontamination_facility = is_hospital or is_emergency
                    existing.has_security = is_emergency or is_hospital
                    existing.is_coordination_center = is_emergency
                    after = (
                        existing.state,
                        existing.district,
                        existing.category,
                        existing.capacity,
                        existing.source,
                    )
                    if before != after:
                        updated += 1
                    skipped += 1
                    continue

                existing_by_key[key] = True

                s = Shelter(
                    name=name[:100],
                    latitude=lat,
                    longitude=lon,
                    shelter_type=shelter_type,
                    category=str(row.get("category", ""))[:50] or None,
                    address=str(row.get("address", "") or "")[:200],
                    capacity=capacity,
                    current_occupancy=0,
                    facilities=facilities,
                    state=state[:100] if state else None,
                    district=district[:100] if district else None,
                    has_hospital_bed=is_hospital,
                    hospital_bed_count=int(capacity * 0.4) if is_hospital else 0,
                    has_icu=is_hospital,
                    has_toxicology_lab=is_hospital,
                    has_decontamination_facility=is_hospital or is_emergency,
                    has_security=is_emergency or is_hospital,
                    is_coordination_center=is_emergency,
                    contact_phone=str(row.get("phone", "") or "")[:15] or None,
                    source=str(row.get("data_source", "OSM"))[:100],
                )
                batch.append(s)

                # Commit in batches of 500
                if len(batch) >= 500:
                    db.session.bulk_save_objects(batch)
                    db.session.commit()
                    added += len(batch)
                    print(f"   ✔  {added} inserted so far…")
                    batch = []

            except Exception as exc:
                errors += 1
                if errors <= 5:
                    print(f"   ⚠️  Row error: {exc}")

        # Final batch
        if batch:
            db.session.bulk_save_objects(batch)
            db.session.commit()
            added += len(batch)
        elif updated:
            db.session.commit()

        total = Shelter.query.count()
        print(f"\n✅  Import complete:")
        print(f"   Added:   {added}")
        print(f"   Updated: {updated}")
        print(f"   Skipped: {skipped} (already in DB)")
        print(f"   Errors:  {errors}")
        print(f"   Total in DB now: {total}")

        # State breakdown
        from sqlalchemy import func
        state_counts = (
            db.session.query(Shelter.state, func.count(Shelter.id))
            .group_by(Shelter.state)
            .order_by(func.count(Shelter.id).desc())
            .all()
        )
        print("\n📊  Shelters by state:")
        for st, cnt in state_counts:
            print(f"   {st or '(no state)':35s} {cnt:>5}")


if __name__ == "__main__":
    clear = "--clear" in sys.argv
    run_import(clear_existing=clear)
