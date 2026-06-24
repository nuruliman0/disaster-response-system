"""
train_shelter_model.py
-----------------------
Trains three ML models as specified in the proposal
(Section 3.5.2 — Machine Learning Model Development):

  1. Random Forest Regressor     → victim density prediction
  2. Logistic Regression         → shelter occupancy (Available / Near Capacity / Overcrowded)
  3. K-Means Clustering          → resource allocation zones

Input:  datasets/processed/shelter_candidates.csv
Output: backend/ml_models/
          random_forest_model.pkl
          logistic_regression_model.pkl
          kmeans_model.pkl
          scaler.pkl
          label_encoder.pkl
          feature_columns.json
          training_report.json
"""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    f1_score,
    mean_absolute_error,
    r2_score,
    silhouette_score,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler

# ── paths ──────────────────────────────────────────────────────────────────────
ROOT        = Path(__file__).resolve().parents[2]
DATA_PATH   = ROOT / "datasets" / "processed" / "shelter_candidates.csv"
MODEL_DIR   = ROOT / "backend" / "ml_models"
MODEL_DIR.mkdir(parents=True, exist_ok=True)

RANDOM_STATE = 42

# ── feature columns ────────────────────────────────────────────────────────────
NUMERIC_FEATURES = [
    "priority_tier",
    "capacity_score",
    "dist_nearest_industrial_km",
    "dist_nearest_hospital_km",
    "population_density_5km",
    "has_road_access",         # bool → 0/1
    "is_government_managed",   # bool → 0/1
]

RF_TARGET     = "victim_density_proxy"   # engineered below
LR_TARGET     = "occupancy_level"        # Available / Near Capacity / Overcrowded
KMEANS_FEATS  = ["lat", "lon", "priority_tier", "capacity_score"]


def load_data() -> pd.DataFrame:
    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATA_PATH}\n"
            "Run: python -m backend.scripts.preprocess_facilities"
        )
    df = pd.read_csv(DATA_PATH)
    print(f"📂  Loaded {len(df)} rows × {len(df.columns)} columns from {DATA_PATH.name}")
    return df


def engineer_rf_target(df: pd.DataFrame) -> pd.DataFrame:
    """
    Create synthetic victim_density_proxy for Random Forest training.
    Formula based on proposal Section 3.5.2.2:
      density ~ population_density_5km * impact_weight(priority) / dist_industrial
    """
    df = df.copy()
    priority_weight = df["priority_tier"].map({1: 1.5, 2: 1.2, 3: 0.8, 4: 0.5}).fillna(0.5)
    safe_dist = df["dist_nearest_industrial_km"].clip(lower=0.5)
    df[RF_TARGET] = (
        df["population_density_5km"] * priority_weight / safe_dist
    ).clip(upper=5000).round(2)
    print(f"   victim_density_proxy: mean={df[RF_TARGET].mean():.1f}, "
          f"max={df[RF_TARGET].max():.1f}")
    return df


def preprocess_features(df: pd.DataFrame) -> tuple[np.ndarray, StandardScaler]:
    """Convert boolean columns and scale numeric features."""
    df_feat = df[NUMERIC_FEATURES].copy()
    df_feat["has_road_access"]       = df_feat["has_road_access"].astype(bool).astype(int)
    df_feat["is_government_managed"] = df_feat["is_government_managed"].astype(bool).astype(int)
    df_feat = df_feat.fillna(df_feat.median(numeric_only=True))

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(df_feat)
    return X_scaled, scaler, df_feat.columns.tolist()


# ══════════════════════════════════════════════════════════════════════════════
# 1. RANDOM FOREST — victim density prediction
# ══════════════════════════════════════════════════════════════════════════════
def train_random_forest(X_train, X_test, y_train, y_test) -> tuple[RandomForestRegressor, dict]:
    print("\n🌲  Training Random Forest (victim density)…")
    rf = RandomForestRegressor(
        n_estimators=200,
        max_depth=12,
        min_samples_split=5,
        min_samples_leaf=2,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )
    rf.fit(X_train, y_train)

    y_pred = rf.predict(X_test)
    r2  = r2_score(y_test, y_pred)
    mae = mean_absolute_error(y_test, y_pred)
    print(f"   R²={r2:.4f}   MAE={mae:.2f}")

    # Feature importance
    importance = dict(zip(NUMERIC_FEATURES, rf.feature_importances_.tolist()))
    top = sorted(importance.items(), key=lambda x: -x[1])[:5]
    print("   Top features:", ", ".join(f"{k}={v:.3f}" for k, v in top))

    metrics = {"r2": round(r2, 4), "mae": round(mae, 2), "feature_importance": importance}
    return rf, metrics


# ══════════════════════════════════════════════════════════════════════════════
# 2. LOGISTIC REGRESSION — shelter occupancy
# ══════════════════════════════════════════════════════════════════════════════
def train_logistic_regression(X_train, X_test, y_train, y_test,
                               le: LabelEncoder) -> tuple[LogisticRegression, dict]:
    print("\n📊  Training Logistic Regression (occupancy level)…")
    lr = LogisticRegression(
        max_iter=1000,
        solver="lbfgs",
        C=1.0,
        random_state=RANDOM_STATE,
        class_weight="balanced",
    )
    lr.fit(X_train, y_train)

    y_pred  = lr.predict(X_test)
    acc     = accuracy_score(y_test, y_pred)
    f1_mac  = f1_score(y_test, y_pred, average="macro")
    class_names = le.classes_.tolist()

    print(f"   Accuracy={acc:.4f}   F1-macro={f1_mac:.4f}")
    report = classification_report(y_test, y_pred, target_names=class_names)
    print(report)

    metrics = {
        "accuracy":   round(acc, 4),
        "f1_macro":   round(f1_mac, 4),
        "classes":    class_names,
        "report":     report,
    }
    return lr, metrics


# ══════════════════════════════════════════════════════════════════════════════
# 3. K-MEANS — resource allocation clustering
# ══════════════════════════════════════════════════════════════════════════════
def determine_optimal_clusters(X: np.ndarray, max_k: int = 10) -> int:
    """Elbow + silhouette to pick optimal k (proposal Section 3.5.2.4)."""
    silhouettes = []
    k_range = range(2, min(max_k + 1, len(X)))
    for k in k_range:
        km = KMeans(n_clusters=k, init="k-means++", n_init=10, random_state=RANDOM_STATE)
        labels = km.fit_predict(X)
        silhouettes.append(silhouette_score(X, labels))
    optimal_k = k_range[int(np.argmax(silhouettes))]
    print(f"   Optimal k={optimal_k}  (silhouette={max(silhouettes):.4f})")
    return optimal_k


def train_kmeans(df: pd.DataFrame) -> tuple[KMeans, StandardScaler, dict]:
    print("\n🗺️   Training K-Means (resource allocation clusters)…")
    feat_df = df[KMEANS_FEATS].copy().fillna(0)
    scaler_km = StandardScaler()
    X_km = scaler_km.fit_transform(feat_df)

    optimal_k = determine_optimal_clusters(X_km)

    km = KMeans(
        n_clusters=optimal_k,
        init="k-means++",
        max_iter=300,
        n_init=10,
        random_state=RANDOM_STATE,
    )
    km.fit(X_km)

    sil = silhouette_score(X_km, km.labels_)
    print(f"   Final silhouette score: {sil:.4f}")

    # Cluster stats
    df_km = df[KMEANS_FEATS].copy()
    df_km["cluster_id"] = km.labels_
    cluster_stats = df_km.groupby("cluster_id").agg(
        count=("lat", "size"),
        center_lat=("lat", "mean"),
        center_lon=("lon", "mean"),
        avg_capacity=("capacity_score", "mean"),
        avg_priority=("priority_tier", "mean"),
    ).round(4).to_dict("index")

    metrics = {
        "n_clusters":       optimal_k,
        "silhouette_score": round(sil, 4),
        "cluster_stats":    cluster_stats,
    }
    return km, scaler_km, metrics


# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════
def train_all():
    print("=" * 60)
    print("  Shelter ML Pipeline — Model Training")
    print("=" * 60)

    df = load_data()
    df = engineer_rf_target(df)

    # ── shared preprocessing ───────────────────────────────────────────────────
    X_scaled, scaler, feat_cols = preprocess_features(df)

    # ── 1. Random Forest ───────────────────────────────────────────────────────
    y_rf = df[RF_TARGET].values
    X_tr_rf, X_te_rf, y_tr_rf, y_te_rf = train_test_split(
        X_scaled, y_rf, test_size=0.2, random_state=RANDOM_STATE
    )
    rf_model, rf_metrics = train_random_forest(X_tr_rf, X_te_rf, y_tr_rf, y_te_rf)

    # ── 2. Logistic Regression ─────────────────────────────────────────────────
    le = LabelEncoder()
    y_lr = le.fit_transform(df[LR_TARGET].fillna("Available"))
    X_tr_lr, X_te_lr, y_tr_lr, y_te_lr = train_test_split(
        X_scaled, y_lr, test_size=0.2, random_state=RANDOM_STATE, stratify=y_lr
    )
    lr_model, lr_metrics = train_logistic_regression(
        X_tr_lr, X_te_lr, y_tr_lr, y_te_lr, le
    )

    # ── 3. K-Means ─────────────────────────────────────────────────────────────
    km_model, km_scaler, km_metrics = train_kmeans(df)

    # ── Save models ────────────────────────────────────────────────────────────
    print("\n💾  Saving models…")
    joblib.dump(rf_model,   MODEL_DIR / "random_forest_model.pkl")
    joblib.dump(lr_model,   MODEL_DIR / "logistic_regression_model.pkl")
    joblib.dump(km_model,   MODEL_DIR / "kmeans_model.pkl")
    joblib.dump(scaler,     MODEL_DIR / "scaler.pkl")
    joblib.dump(km_scaler,  MODEL_DIR / "kmeans_scaler.pkl")
    joblib.dump(le,         MODEL_DIR / "label_encoder.pkl")

    (MODEL_DIR / "feature_columns.json").write_text(
        json.dumps({"numeric_features": feat_cols, "kmeans_features": KMEANS_FEATS}, indent=2)
    )

    # ── Training report ────────────────────────────────────────────────────────
    report = {
        "dataset": {
            "total_records": len(df),
            "label_distribution": df[LR_TARGET].value_counts().to_dict(),
            "category_distribution": df["shelter_category"].value_counts().head(20).to_dict(),
        },
        "random_forest":      rf_metrics,
        "logistic_regression": lr_metrics,
        "kmeans":             km_metrics,
    }
    report_path = MODEL_DIR / "training_report.json"
    report_path.write_text(json.dumps(report, indent=2, default=str))

    print("\n✅  All models saved to:", MODEL_DIR)
    print("\n📈  Training Summary:")
    print(f"    Random Forest   R²          = {rf_metrics['r2']}")
    print(f"    Logistic Reg.   Accuracy    = {lr_metrics['accuracy']}")
    print(f"    Logistic Reg.   F1-macro    = {lr_metrics['f1_macro']}")
    print(f"    K-Means         Silhouette  = {km_metrics['silhouette_score']}")
    print(f"    K-Means         n_clusters  = {km_metrics['n_clusters']}")
    print(f"\n    Full report → {report_path}")


if __name__ == "__main__":
    train_all()
