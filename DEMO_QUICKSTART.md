# Demo Quickstart

## One-command start

From project root:

```bash
bash demo_start.sh
```

This will:

1. seed/update demo data for users, shelters, resources, incidents, alerts, predictions
2. start the backend server on `http://127.0.0.1:5000`

Login URL:

- `http://127.0.0.1:5000/login`

Dashboard URL:

- `http://127.0.0.1:5000/dashboard`

## API smoke check (optional, second terminal)

```bash
bash backend/scripts/demo_api_smoke.sh
```

Expected output includes counts for:

- shelters
- resources
- incidents
- alerts
- GIS coverage summary

## Demo credentials

- admin user: `admin`
- admin password: `admin123`
- responder user: `responder1`
- responder password: `responder123`
