# routes/risk_data.py
from flask import jsonify, request

from ..models.risk_data import HistoricalIncident, IndustrialZone, PopulationLayer
from .auth import login_required


def register_risk_data_routes(app):

    @app.route("/api/risk-data/industrial-zones", methods=["GET"])
    @login_required
    def get_stored_industrial_zones():
        place_key = request.args.get("place_key")
        query = IndustrialZone.query
        if place_key:
            query = query.filter_by(place_key=place_key)

        zones = query.order_by(IndustrialZone.risk_score.desc(), IndustrialZone.name.asc()).all()
        return jsonify([zone.to_dict() for zone in zones])

    @app.route("/api/risk-data/historical-incidents", methods=["GET"])
    @login_required
    def get_historical_incidents():
        state = request.args.get("state")
        query = HistoricalIncident.query
        if state:
            query = query.filter(HistoricalIncident.state.ilike(state))

        incidents = query.order_by(HistoricalIncident.incident_date.desc()).all()
        return jsonify([incident.to_dict() for incident in incidents])

    @app.route("/api/risk-data/population-layers", methods=["GET"])
    @login_required
    def get_population_layers():
        geography = request.args.get("geography")
        query = PopulationLayer.query
        if geography:
            query = query.filter(PopulationLayer.geography.ilike(geography))

        layers = query.order_by(PopulationLayer.year.desc(), PopulationLayer.geography.asc()).all()
        return jsonify([layer.to_dict() for layer in layers])
