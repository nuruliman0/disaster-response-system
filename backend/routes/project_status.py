# routes/project_status.py
import json
from pathlib import Path

from flask import jsonify

from .auth import login_required


MODEL_REPORT_PATH = Path(__file__).resolve().parents[1] / "ml_models" / "training_report.json"


DATA_SOURCES = [
    {
        "name": "OpenStreetMap Overpass API",
        "use": "Geocoded industrial zones, police stations, fire stations, hotels, community centres and other candidate response facilities.",
        "status": "Integrated through backend scripts and local GeoJSON/CSV preprocessing.",
        "url": "https://overpass-api.de/",
        "note": "Used because some Malaysian official datasets provide counts but not complete latitude/longitude coverage.",
    },
    {
        "name": "Fire and Rescue Department of Malaysia Open Data",
        "use": "Official reference source for JBPM fire station and fire/rescue statistics datasets.",
        "status": "Planned validation source for Bomba station completeness and historical fire calls.",
        "url": "https://www.bomba.gov.my/en/data-terbuka/",
    },
    {
        "name": "Malaysia Open Data archive",
        "use": "State datasets such as fire station locations in selected states and public safety statistics.",
        "status": "Used as official cross-check where geocoded state datasets exist.",
        "url": "https://archive.data.gov.my/",
    },
    {
        "name": "DOSH occupational accident statistics",
        "use": "Historical occupational accident and industrial safety statistics for Malaysia.",
        "status": "Planned source for replacing proxy historical incident records with verified cases.",
        "url": "https://intranet.dosh.gov.my/statistic-v/occupational-accident-statistics",
    },
    {
        "name": "DOSM / OpenDOSM population datasets",
        "use": "Population count and density by state or district for exposure calculation.",
        "status": "Integrated through population import scripts and population layer table.",
        "url": "https://open.dosm.gov.my/",
    },
    {
        "name": "NADMA disaster publications",
        "use": "Official disaster reports and daily disaster publication context.",
        "status": "Planned supporting source for incident validation and report citations.",
        "url": "https://www.nadma.gov.my/bi/publication/laporan-harian-bencana",
    },
]


def _load_training_report():
    if not MODEL_REPORT_PATH.exists():
        return {}
    try:
        return json.loads(MODEL_REPORT_PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _model_metrics():
    report = _load_training_report()
    return {
        "dataset_records": report.get("dataset", {}).get("total_records"),
        "label_distribution": report.get("dataset", {}).get("label_distribution", {}),
        "random_forest": {
            "target": "victim density proxy",
            "r2": report.get("random_forest", {}).get("r2"),
            "mae": report.get("random_forest", {}).get("mae"),
            "main_features": report.get("random_forest", {}).get("feature_importance", {}),
        },
        "logistic_regression": {
            "target": "shelter occupancy level",
            "accuracy": report.get("logistic_regression", {}).get("accuracy"),
            "f1_macro": report.get("logistic_regression", {}).get("f1_macro"),
            "classes": report.get("logistic_regression", {}).get("classes", []),
        },
        "kmeans": {
            "target": "resource allocation clusters",
            "n_clusters": report.get("kmeans", {}).get("n_clusters"),
            "silhouette_score": report.get("kmeans", {}).get("silhouette_score"),
        },
        "validation_note": (
            "Current scores are internal train/test metrics from the prepared shelter candidate dataset. "
            "They must be reported together with dataset limitations because some target labels are engineered/proxy labels. "
            "Operational accuracy is measured separately in the prediction evaluation report by comparing predicted_victim_count "
            "against the final incident victim_count."
        ),
        "training_limitations": [
            "Random Forest currently learns victim_density_proxy, an engineered target derived from population density, facility priority and distance to industrial zones.",
            "Logistic Regression currently learns occupancy_level labels generated during preprocessing, not live shelter admission records.",
            "K-Means is unsupervised, so silhouette score measures cluster separation rather than prediction correctness.",
            "Real accuracy requires verified historical incidents and final victim counts; this is now handled by the Reports > Prediction Evaluation table.",
        ],
    }


def register_project_status_routes(app):

    @app.route("/api/project/methodology", methods=["GET"])
    @login_required
    def get_project_methodology():
        return jsonify({
            "victim_density": {
                "formula": "predicted_victims = exposed_area_km2 * population_density_per_km2 * incident_impact_rate * severity_factor",
                "exposed_area": "exposed_area_km2 = pi * radius_km^2",
                "radius_source": "Incident profile radius, with optional request override for simulation/testing.",
                "severity_factor": {"low": 0.65, "medium": 1.0, "high": 1.55},
                "accuracy_check": [
                    "Compare predicted victims with actual/recorded victim_count after an incident is updated.",
                    "Calculate MAE/RMSE for victim count predictions when enough verified incidents exist.",
                    "Show confidence lower when population density comes from state fallback instead of verified population layer.",
                ],
            },
            "risk_level": {
                "formula": "risk_score = severity component + exposure ratio component + incident type impact component",
                "thresholds": {"Low": "< 40", "Medium": "40 to 70", "High": "> 70"},
                "map_formula": "industrial_zone_risk = base + area_score + nearby_historical_incident_score + hazard_keyword_bonus",
                "heatmap": "Heatmap intensity uses zone risk_score/100 and active incident severity/victim boost at latitude/longitude points.",
                "accuracy_check": "Validate high-risk zones against DOSH/JBPM/NADMA historical incident records and compare predicted risk class with observed incident severity.",
            },
            "models": _model_metrics(),
            "data_sources": DATA_SOURCES,
        })
