"""
shelter_ml.py
-------------
ML inference utility for shelter suitability prediction.
Loads trained models once at import time and exposes prediction functions
used by the Flask API routes.

Models:
  - Random Forest       → victim density prediction (regression)
  - Logistic Regression → shelter occupancy classification
  - K-Means             → resource allocation cluster assignment
"""

import json
import math
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

MODEL_DIR = Path(__file__).resolve().parent

# ── Load models (lazy, cached) ─────────────────────────────────────────────────
@lru_cache(maxsize=1)
def _load_models():
    rf      = joblib.load(MODEL_DIR / "random_forest_model.pkl")
    lr      = joblib.load(MODEL_DIR / "logistic_regression_model.pkl")
    km      = joblib.load(MODEL_DIR / "kmeans_model.pkl")
    scaler  = joblib.load(MODEL_DIR / "scaler.pkl")
    km_sc   = joblib.load(MODEL_DIR / "kmeans_scaler.pkl")
    le      = joblib.load(MODEL_DIR / "label_encoder.pkl")
    with open(MODEL_DIR / "feature_columns.json") as f:
        cols = json.load(f)
    return rf, lr, km, scaler, km_sc, le, cols


def _build_feature_vector(shelter_data: dict, feat_cols: list) -> np.ndarray:
    """Convert shelter dict to scaled feature vector."""
    rf, lr, km, scaler, km_sc, le, cols = _load_models()

    row = {
        "priority_tier":               shelter_data.get("priority_tier", 3),
        "capacity_score":              shelter_data.get("capacity_score", 2),
        "dist_nearest_industrial_km":  shelter_data.get("dist_nearest_industrial_km", 10.0),
        "dist_nearest_hospital_km":    shelter_data.get("dist_nearest_hospital_km", 5.0),
        "population_density_5km":      shelter_data.get("population_density_5km", 500.0),
        "has_road_access":             int(shelter_data.get("has_road_access", True)),
        "is_government_managed":       int(shelter_data.get("is_government_managed", False)),
    }
    # Use only the columns the model was trained on (in the same order)
    numeric_features = cols.get("numeric_features", list(row.keys()))
    X = pd.DataFrame([[row[c] for c in numeric_features]], columns=numeric_features)
    return scaler.transform(X)


# ── Public API ─────────────────────────────────────────────────────────────────

def predict_victim_density(shelter_data: dict) -> dict:
    """
    Predict victim density using Random Forest.

    Args:
        shelter_data: dict with feature keys (priority_tier, capacity_score,
                      dist_nearest_industrial_km, dist_nearest_hospital_km,
                      population_density_5km, has_road_access, is_government_managed)
    Returns:
        dict with predicted_victim_density, risk_level
    """
    rf, *_ = _load_models()
    _, _, _, cols = _load_models()[-1], None, None, _load_models()[-1]
    rf, lr, km, scaler, km_sc, le, cols = _load_models()

    X = _build_feature_vector(shelter_data, cols["numeric_features"])
    density = float(rf.predict(X)[0])

    return {
        "predicted_victim_density": round(density, 1),
        "risk_level": (
            "High"   if density > 200 else
            "Medium" if density > 50  else
            "Low"
        ),
    }


def predict_occupancy(shelter_data: dict) -> dict:
    """
    Predict shelter occupancy level using Logistic Regression.

    Returns:
        dict with occupancy_level, probability, all_probabilities
    """
    rf, lr, km, scaler, km_sc, le, cols = _load_models()
    X = _build_feature_vector(shelter_data, cols["numeric_features"])

    pred_class  = lr.predict(X)[0]
    pred_proba  = lr.predict_proba(X)[0]
    label       = le.inverse_transform([pred_class])[0]
    class_names = le.classes_.tolist()

    return {
        "occupancy_level":    label,
        "probability":        round(float(pred_proba[pred_class]), 3),
        "all_probabilities":  {
            cls: round(float(p), 3)
            for cls, p in zip(class_names, pred_proba)
        },
    }


def predict_resource_cluster(lat: float, lon: float,
                              priority_tier: int = 3,
                              capacity_score: int = 2) -> dict:
    """
    Assign a shelter to a K-Means resource allocation cluster.

    Returns:
        dict with cluster_id, cluster_priority_rank
    """
    rf, lr, km, scaler, km_sc, le, cols = _load_models()
    kmeans_features = cols.get("kmeans_features", ["lat", "lon", "priority_tier", "capacity_score"])
    X = pd.DataFrame([[lat, lon, priority_tier, capacity_score]], columns=kmeans_features)
    X_scaled  = km_sc.transform(X)
    cluster   = int(km.predict(X_scaled)[0])

    return {
        "cluster_id":            cluster,
        "n_clusters":            km.n_clusters,
    }


def score_shelter_suitability(shelter: dict, incident: dict) -> dict:
    """
    Full suitability scoring for one shelter given an incident.

    Args:
        shelter: dict with lat, lon, shelter_category, capacity, current_occupancy, etc.
        incident: dict with lat, lon, incident_type, severity, radius_km

    Returns:
        Comprehensive suitability dict including ML predictions + distance + composite score.
    """
    from math import radians, cos, sin, asin, sqrt

    # ── Distance ──────────────────────────────────────────────────────────────
    def haversine(lat1, lon1, lat2, lon2):
        R = 6371
        dlat = radians(lat2 - lat1)
        dlon = radians(lon2 - lon1)
        a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
        return R * 2 * asin(sqrt(a))

    dist_km = haversine(
        incident.get("lat", 0), incident.get("lon", 0),
        shelter.get("lat", 0),  shelter.get("lon", 0)
    )

    # ── Capacity features ─────────────────────────────────────────────────────
    CAPACITY_SCORE_MAP = {
        "hospital": 5, "stadium": 5, "university": 5,
        "convention_centre": 4, "college": 4, "hotel": 4, "military_barracks": 4,
        "fire_station": 3, "police_station": 3, "sports_centre": 3, "community_centre": 3,
        "clinic": 2, "occupational_health": 2, "health_facility": 2,
        "pharmacy": 2, "motel": 2, "civil_defence": 2, "government_office": 2,
        "mosque": 2, "church": 2, "temple": 2, "warehouse": 1,
    }
    PRIORITY_MAP = {
        "hospital": 1, "clinic": 1, "occupational_health": 1, "health_facility": 1, "pharmacy": 1,
        "police_station": 2, "fire_station": 2, "military_barracks": 2, "civil_defence": 2,
        "hotel": 3, "motel": 3, "community_centre": 3, "stadium": 3,
        "sports_centre": 3, "university": 3, "college": 3, "convention_centre": 3,
        "mosque": 4, "temple": 4, "church": 4, "government_office": 4, "warehouse": 4,
    }

    cat           = shelter.get("shelter_category") or shelter.get("shelter_type", "")
    capacity_score = CAPACITY_SCORE_MAP.get(cat, 2)
    priority_tier  = PRIORITY_MAP.get(cat, 3)

    shelter_data = {
        "priority_tier":              priority_tier,
        "capacity_score":             capacity_score,
        "dist_nearest_industrial_km": dist_km,
        "dist_nearest_hospital_km":   dist_km if "hospital" not in cat else 0.1,
        "population_density_5km":     shelter.get("population_density_5km", 500.0),
        "has_road_access":            True,
        "is_government_managed":      priority_tier <= 2,
    }

    # ── ML predictions ────────────────────────────────────────────────────────
    victim_pred   = predict_victim_density(shelter_data)
    occupancy_pred = predict_occupancy(shelter_data)
    cluster_pred  = predict_resource_cluster(
        shelter.get("lat", 0), shelter.get("lon", 0),
        priority_tier, capacity_score
    )

    # ── Composite suitability score (0-100) ───────────────────────────────────
    occ_label = occupancy_pred["occupancy_level"]
    occ_score = {"Available": 90, "Near Capacity": 55, "Overcrowded": 10}.get(occ_label, 50)
    dist_score = max(0, 100 - dist_km * 5)          # penalise distance
    tier_score = {1: 100, 2: 85, 3: 65, 4: 40}.get(priority_tier, 50)

    composite = round(
        occ_score   * 0.45 +
        dist_score  * 0.30 +
        tier_score  * 0.25,
        1
    )

    return {
        "shelter_category":     cat,
        "priority_tier":        priority_tier,
        "distance_km":          round(dist_km, 2),
        "ml_predictions": {
            "victim_density":   victim_pred,
            "occupancy":        occupancy_pred,
            "resource_cluster": cluster_pred,
        },
        "suitability_score":    composite,
        "recommendation":       _get_recommendation(occ_label, priority_tier, dist_km),
    }


def _get_recommendation(occ_label: str, tier: int, dist_km: float) -> str:
    if occ_label == "Overcrowded":
        return "Not recommended — facility will be overwhelmed"
    if dist_km > 30:
        return "Distant — consider closer options first"
    if tier == 1:
        return "Primary choice — medical facility with emergency capability"
    if tier == 2:
        return "Emergency coordination centre — high priority"
    if tier == 3:
        return "Mass accommodation — good for large-scale evacuation"
    return "Community support facility — use as supplement"
