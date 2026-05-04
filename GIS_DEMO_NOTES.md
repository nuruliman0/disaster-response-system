# GIS Demo Notes

## Status

As of 2026-05-04, the industrial-zones GIS module is prepared for all Malaysian states and federal territories.

Ready region datasets:

- Johor
- Kedah
- Kelantan
- Melaka
- Negeri Sembilan
- Pahang
- Perak
- Perlis
- Pulau Pinang
- Sabah
- Sarawak
- Selangor
- Terengganu
- Kuala Lumpur
- Labuan
- Putrajaya

Optional large-area dataset still separate:

- Malaysia

## What The GIS Module Does

- Pulls industrial landuse features from OpenStreetMap via `osmnx`
- Cleans the result to keep polygon industrial areas
- Saves each place to its own GeoJSON file
- Generates a plot image for each place
- Builds a GIS coverage catalog for the UI

## Main Files

- `backend/scripts/fetch_industrial_zones.py`
- `backend/scripts/plot_industrial_zones.py`
- `backend/scripts/prefetch_malaysia_gis.py`
- `backend/scripts/gis_catalog.py`
- `backend/scripts/malaysia_places.py`
- `backend/routes/geodata.py`
- `frontend/index.html`
- `frontend/app.js`
- `frontend/styles.css`

## Demo Route

- Login page: `/login`
- Dashboard page: `/dashboard`
- Legacy viewer page: `/industrial-zones-viewer`

## Demo Flow

1. Log in on `/login`.
2. Choose a Malaysian state or federal territory from the dropdown.
3. Click `Load Existing` to show prepared GIS data instantly.
4. Use `Refresh from OpenStreetMap` only if you want to re-fetch that place live.
5. Show the generated plot and the named industrial-zone list on the right.

## Notes

- The UI now uses grouped dropdown choices instead of manual typing.
- The named industrial-zone panel now shows the full list with search.
- The catalog summary shows how many regions are already prepared.
