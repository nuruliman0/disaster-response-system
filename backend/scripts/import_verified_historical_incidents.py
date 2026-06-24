"""
Import verified historical industrial incident records from CSV.

Expected CSV columns:
incident_type,title,location_name,state,latitude,longitude,severity,casualty_count,
incident_date,source_name,source_url,notes

Usage:
    venv/bin/python -m backend.scripts.import_verified_historical_incidents data/historical_incidents/verified_industrial_incidents_template.csv
"""

import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app import app
from backend.models.risk_data import HistoricalIncident
from backend.models.user import db


REQUIRED_COLUMNS = {
    "incident_type",
    "title",
    "location_name",
    "state",
    "severity",
    "casualty_count",
    "incident_date",
    "source_name",
    "source_url",
}


def parse_date(value):
    if pd.isna(value) or not str(value).strip():
        return None
    return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()


def clean_float(value):
    if pd.isna(value) or value == "":
        return None
    return float(value)


def import_verified_incidents(csv_path):
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV not found: {path}")

    df = pd.read_csv(path)
    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")

    added = updated = skipped = 0
    with app.app_context():
        for _, row in df.iterrows():
            source_url = str(row.get("source_url", "") or "").strip()
            title = str(row.get("title", "") or "").strip()
            if not title or "Example verified case" in title:
                skipped += 1
                continue

            incident = HistoricalIncident.query.filter_by(title=title, source_url=source_url).first()
            if incident is None:
                incident = HistoricalIncident(title=title, source_url=source_url)
                db.session.add(incident)
                added += 1
            else:
                updated += 1

            incident.incident_type = str(row.get("incident_type", "") or "").strip()
            incident.location_name = str(row.get("location_name", "") or "").strip()
            incident.state = str(row.get("state", "") or "").strip()
            incident.latitude = clean_float(row.get("latitude"))
            incident.longitude = clean_float(row.get("longitude"))
            incident.severity = str(row.get("severity", "medium") or "medium").strip().lower()
            incident.casualty_count = int(row.get("casualty_count") or 0)
            incident.incident_date = parse_date(row.get("incident_date"))
            incident.source_name = str(row.get("source_name", "") or "").strip()
            incident.notes = str(row.get("notes", "") or "").strip()
            incident.is_simulated = False

        db.session.commit()

    print("Verified historical incident import complete")
    print(f"Added: {added}")
    print(f"Updated: {updated}")
    print(f"Skipped template/blank rows: {skipped}")


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else ROOT / "data/historical_incidents/verified_industrial_incidents_template.csv"
    import_verified_incidents(csv_path)


if __name__ == "__main__":
    main()
