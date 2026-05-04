# routes/geodata.py
import json
from flask import jsonify, request, send_file
from .auth import login_required
from ..scripts.fetch_industrial_zones import (
    DEFAULT_PLACE,
    build_output_path,
    fetch_industrial_zones,
    load_industrial_zones,
    slugify_place,
)
from ..scripts.gis_catalog import build_catalog, write_catalog
from ..scripts.malaysia_places import ALL_AVAILABLE_PLACES, PLACE_GROUPS
from ..scripts.plot_industrial_zones import build_plot_path, plot_industrial_zones


def register_geodata_routes(app):

    @app.route('/api/industrial-zones/places', methods=['GET'])
    @login_required
    def get_recommended_places():
        return jsonify({
            'default_place': DEFAULT_PLACE,
            'places': ALL_AVAILABLE_PLACES,
            'groups': PLACE_GROUPS,
        })

    @app.route('/api/industrial-zones/catalog', methods=['GET'])
    @login_required
    def get_catalog():
        return jsonify(build_catalog())

    @app.route('/api/industrial-zones', methods=['GET'])
    @login_required
    def get_industrial_zones():
        place = request.args.get('place', DEFAULT_PLACE)
        output_path = build_output_path(place)

        if not output_path.exists():
            return jsonify({
                'error': 'Industrial zones data not found',
                'message': 'Run the fetch script or call the refresh endpoint first',
                'place': place
            }), 404

        gdf = load_industrial_zones(place=place)
        geojson = json.loads(gdf.to_json())

        return jsonify({
            'place': place,
            'place_key': slugify_place(place),
            'feature_count': len(gdf),
            'named_zone_count': len({
                str(name).strip()
                for name in gdf["name"].dropna().tolist()
                if str(name).strip()
            }) if "name" in gdf.columns else 0,
            'source_file': str(output_path),
            'plot_file': str(build_plot_path(place)),
            'geojson': geojson
        })

    @app.route('/api/industrial-zones/plot', methods=['GET'])
    @login_required
    def get_industrial_zones_plot():
        place = request.args.get('place', DEFAULT_PLACE)
        plot_path = build_plot_path(place)

        if not plot_path.exists():
            return jsonify({
                'error': 'Industrial zones plot not found',
                'message': 'Refresh this place first to generate the image',
                'place': place
            }), 404

        return send_file(plot_path, mimetype='image/png')

    @app.route('/api/industrial-zones/refresh', methods=['POST'])
    @login_required
    def refresh_industrial_zones():
        data = request.get_json(silent=True) or {}
        place = request.args.get('place') or data.get('place', DEFAULT_PLACE)

        try:
            output_path, feature_count = fetch_industrial_zones(place=place)
        except Exception as exc:
            return jsonify({
                'error': 'Failed to fetch industrial zones',
                'details': str(exc)
            }), 500

        plot_path = build_plot_path(place)
        plot_warning = None
        try:
            plot_path, _ = plot_industrial_zones(place=place)
        except Exception as exc:
            plot_warning = str(exc)

        _, catalog = write_catalog()

        return jsonify({
            'message': 'Industrial zones updated',
            'place': place,
            'place_key': slugify_place(place),
            'feature_count': feature_count,
            'source_file': str(output_path),
            'plot_file': str(plot_path),
            'plot_warning': plot_warning,
            'catalog_ready_count': catalog['ready_count'],
            'catalog_total_count': catalog['total_count'],
        })
