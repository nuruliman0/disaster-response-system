"""
fetch_population.py
-------------------
Downloads OpenDOSM district-level population data for Malaysia.
Used to compute population_density_5km feature for the shelter ML model.

Sources tried in order:
  1. OpenDOSM data catalogue CSV (open.dosm.gov.my)
  2. Fallback: embedded district population table (Selangor-focused)

Output: datasets/raw/population_by_district.csv
"""

import io
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "datasets" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_PATH = RAW_DIR / "population_by_district.csv"

# OpenDOSM data catalogue — population by administrative district
DOSM_URLS = [
    # Population and demography by administrative district (latest)
    "https://storage.dosm.gov.my/population/population_district.csv",
    # Fallback mirror
    "https://raw.githubusercontent.com/dosm-malaysia/data-open/main/datasets/demography/population_district.csv",
]

# ── Embedded fallback: district population for Selangor + KL + Putrajaya ───────
# Source: DOSM 2023 estimates
FALLBACK_DATA = [
    # state, district, population, area_km2, lat, lon
    ("W.P. Kuala Lumpur",   "Kuala Lumpur",       2.0e6,  243,   3.1390, 101.6869),
    ("W.P. Putrajaya",      "Putrajaya",          1.1e5,   49,   2.9264, 101.6964),
    ("Selangor",            "Petaling",           2.0e6,  488,   3.1073, 101.6067),
    ("Selangor",            "Klang",              8.0e5,  641,   3.0449, 101.4450),
    ("Selangor",            "Gombak",             7.2e5,  634,   3.2515, 101.7323),
    ("Selangor",            "Hulu Langat",        8.5e5,  1279,  2.9574, 101.8350),
    ("Selangor",            "Sepang",             3.5e5,  1010,  2.7328, 101.7153),
    ("Selangor",            "Kuala Langat",       2.2e5,  900,   2.8158, 101.5148),
    ("Selangor",            "Kuala Selangor",     2.2e5,  1306,  3.3413, 101.2553),
    ("Selangor",            "Sabak Bernam",       9.5e4,  1245,  3.7693, 100.9864),
    ("Selangor",            "Hulu Selangor",      2.1e5,  1790,  3.5667, 101.5000),
    ("Selangor",            "Shah Alam",          6.5e5,   292,  3.0738, 101.5183),
    # Johor
    ("Johor",               "Johor Bahru",        1.8e6,  1816,  1.4927, 103.7414),
    ("Johor",               "Kluang",             3.6e5,  2871,  2.0266, 103.3179),
    # Perak
    ("Perak",               "Kinta",              7.5e5,  1319,  4.5921, 101.0901),
    # Penang
    ("Pulau Pinang",        "Timur Laut",         4.5e5,   103,  5.4141, 100.3288),
    ("Pulau Pinang",        "Barat Daya",         3.0e5,   146,  5.2809, 100.4624),
    # Negeri Sembilan
    ("Negeri Sembilan",     "Seremban",           5.5e5,  1025,  2.7297, 101.9381),
    # Melaka
    ("Melaka",              "Melaka Tengah",      5.0e5,   303,  2.2055, 102.2501),
]


def download_dosm_population(output_path: Path = OUTPUT_PATH) -> Path:
    """Try to download OpenDOSM population CSV; fall back to embedded table."""

    for url in DOSM_URLS:
        try:
            print(f"⬇️  Trying OpenDOSM: {url}")
            resp = requests.get(url, timeout=30)
            resp.raise_for_status()
            df = pd.read_csv(io.StringIO(resp.text))
            print(f"   ✅ Downloaded {len(df)} rows")

            # Normalise column names
            df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

            # We need: state, district, population, area_km2 (or density)
            # OpenDOSM schema may vary; try to extract what we can
            required = {"state", "district", "population"}
            if required.issubset(set(df.columns)):
                # Add approximate district centroids if not present
                if "lat" not in df.columns:
                    df["lat"] = None
                    df["lon"] = None
                if "area_km2" not in df.columns:
                    df["area_km2"] = None

                df["population"] = pd.to_numeric(df["population"], errors="coerce")
                df = df.dropna(subset=["population"])
                df = _add_density(df)
                df.to_csv(output_path, index=False)
                print(f"✅  Saved {len(df)} districts → {output_path}")
                return output_path
            else:
                print(f"   ⚠️  Missing columns: {required - set(df.columns)}")
        except Exception as exc:
            print(f"   ⚠️  Failed: {exc}")

    # ── Fallback ────────────────────────────────────────────────────────────────
    print("ℹ️   Using embedded district population fallback (Selangor-centric)…")
    rows = []
    for entry in FALLBACK_DATA:
        state, district, pop, area, lat, lon = entry
        rows.append({
            "state":      state,
            "district":   district,
            "population": pop,
            "area_km2":   area,
            "lat":        lat,
            "lon":        lon,
        })
    df = pd.DataFrame(rows)
    df = _add_density(df)
    df.to_csv(output_path, index=False)
    print(f"✅  Saved {len(df)} districts (fallback) → {output_path}")
    return output_path


def _add_density(df: pd.DataFrame) -> pd.DataFrame:
    """Add population_density_per_km2 column."""
    if "area_km2" in df.columns:
        df["area_km2"] = pd.to_numeric(df["area_km2"], errors="coerce")
        df["population_density_per_km2"] = (
            df["population"] / df["area_km2"].replace(0, float("nan"))
        ).round(1)
    else:
        df["population_density_per_km2"] = None
    return df


if __name__ == "__main__":
    download_dosm_population()
