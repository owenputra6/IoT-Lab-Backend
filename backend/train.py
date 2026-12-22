"""Train two models with calendar-day holdout and export auditable metrics."""

from __future__ import annotations

import argparse
from datetime import timedelta
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from xikea.features import OCC_FEATURES, TIME_FEATURES, humidity_ratio, recommend_features


def metrics(y: np.ndarray, prob: np.ndarray) -> dict:
    pred = (prob >= 0.5).astype(int)
    out = {
        "n": int(len(y)), "positive_rate": round(float(np.mean(y)), 4),
        "f1": round(float(f1_score(y, pred, zero_division=0)), 4),
        "precision": round(float(precision_score(y, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y, pred, zero_division=0)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(y, pred)), 4),
    }
    if len(np.unique(y)) == 2:
        out["roc_auc"] = round(float(roc_auc_score(y, prob)), 4)
    return out


def load_data(path: Path, sensor: str = "DHT11") -> tuple[pd.DataFrame, dict]:
    if sensor not in ("DHT11", "DHT22"):
        raise ValueError("sensor must be DHT11 or DHT22")
    raw = pd.read_csv(path, dtype=str)
    numeric_cols = OCC_FEATURES + ["Occupancy"]
    numeric = raw[numeric_cols].apply(pd.to_numeric, errors="coerce")
    ts = pd.to_datetime(raw["date"], format="%m/%d/%Y %H:%M", errors="coerce")
    valid = numeric.notna().all(axis=1) & ts.notna() & numeric["Occupancy"].isin([0, 1])
    clean = raw.loc[valid].copy()
    clean["timestamp"] = ts.loc[valid]
    for col in numeric_cols:
        clean[col] = numeric.loc[valid, col]
    exact_dupes = int(clean.duplicated(subset=["date"] + numeric_cols).sum())
    # Do not delete equal-minute observations: timestamps are truncated to minutes.
    clean = clean.sort_values("timestamp", kind="stable").reset_index(drop=True)
    # Proxy the chosen sensor's reporting resolution. Source sensor is unknown.
    decimals = 0 if sensor == "DHT11" else 1
    clean["Temperature"] = clean["Temperature"].round(decimals)
    clean["Humidity"] = clean["Humidity"].round(decimals)
    clean["HumidityRatio"] = np.array([
        humidity_ratio(t, h) for t, h in zip(clean.Temperature, clean.Humidity)
    ])
    clean["Occupancy"] = clean["Occupancy"].astype(int)
    summary = {
        "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "raw_rows": len(raw), "invalid_header_rows": int((~valid).sum()),
        "valid_rows": len(clean), "original_exact_duplicate_rows_retained": exact_dupes,
        "source_date_range": [str(clean.timestamp.min()), str(clean.timestamp.max())],
        "label_counts": {str(k): int(v) for k, v in clean.Occupancy.value_counts().sort_index().items()},
        "sensor_preparation": f"Proxy {sensor}: round temperature and RH to {decimals} decimals, recompute humidity ratio. The dataset's original sensor is not identified.",
    }
    return clean, summary


def partition(ts: pd.Series) -> np.ndarray:
    # Fixed calendar cutoffs are also used to assign the recommender target hour.
    d = ts.dt.normalize()
    return np.where(d < pd.Timestamp("2015-02-12"), "train", np.where(d < pd.Timestamp("2015-02-14"), "validation", "test"))


def build_recommender_rows(df: pd.DataFrame, occ_model) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, list]:
    work = df.copy()
    work["occ_pred"] = (occ_model.predict_proba(work[OCC_FEATURES])[:, 1] >= 0.5).astype(int)
    # Sensor and prediction summaries are computed independently per clock hour.
    work["hour"] = work.timestamp.dt.floor("h")
    agg = work.groupby("hour", sort=True).agg(
        temperature=("Temperature", "last"), humidity=("Humidity", "last"),
        ratio=("HumidityRatio", "last"), occupancy_prediction=("occ_pred", "last"),
        occupied=("Occupancy", "max"), samples=("Occupancy", "size"),
    )
    hours = list(agg.index)
    rows, labels, parts, anchors = [], [], [], []
    for hour in hours:
        if agg.at[hour, "samples"] < 20:
            continue
        recent = work[(work.timestamp >= hour + timedelta(minutes=50)) & (work.timestamp < hour + timedelta(hours=1))]
        if recent.empty:
            continue
        now = hour + timedelta(hours=1)
        latest_temp = float(agg.at[hour, "temperature"])
        recent_rate = float(recent.occ_pred.mean())
        temp_delta = float(recent.Temperature.iloc[-1] - recent.Temperature.iloc[0])
        occ_state = int(agg.at[hour, "occupancy_prediction"])
        for target in [now + timedelta(hours=h) for h in range(24)]:
            if target not in agg.index or agg.at[target, "samples"] < 20:
                continue
            # Only compare anchors and targets in the same split, preventing
            # future test labels from entering a training row.
            anchor_part = partition(pd.Series([hour]))[0]
            target_part = partition(pd.Series([target]))[0]
            if anchor_part != target_part:
                continue
            rows.append(recommend_features(
                now, latest_temp, float(agg.at[hour, "humidity"]),
                float(agg.at[hour, "ratio"]), occ_state, recent_rate,
                temp_delta, target,
            ))
            labels.append(int(agg.at[target, "occupied"]))
            parts.append(anchor_part)
            anchors.append(str(hour))
    return pd.DataFrame(rows, columns=TIME_FEATURES), np.array(labels), np.array(parts), anchors


def train_sensor(path: Path, sensor: str) -> tuple[dict, object, object]:
    df, lineage = load_data(path, sensor)
    split = partition(df.timestamp)
    x = df[OCC_FEATURES]
    y = df.Occupancy.to_numpy()
    candidates = {
        "logistic": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced", random_state=42)),
        "random_forest": RandomForestClassifier(n_estimators=120, max_depth=7, min_samples_leaf=30, n_jobs=-1, random_state=42),
        "hist_gradient_boosting": HistGradientBoostingClassifier(max_iter=120, max_leaf_nodes=12, min_samples_leaf=40, l2_regularization=2, random_state=42),
    }
    validation_scores = {}
    for name, model in candidates.items():
        model.fit(x[split == "train"], y[split == "train"])
        validation_scores[name] = metrics(y[split == "validation"], model.predict_proba(x[split == "validation"])[:, 1])
    winner = max(candidates, key=lambda n: validation_scores[n]["f1"])
    occ_model = candidates[winner].fit(x[split != "test"], y[split != "test"])
    occ_test = metrics(y[split == "test"], occ_model.predict_proba(x[split == "test"])[:, 1])

    time_x, time_y, time_split, anchors = build_recommender_rows(df, occ_model)
    recommender = make_pipeline(StandardScaler(), LogisticRegression(C=0.2, max_iter=2000, random_state=42))
    recommender.fit(time_x.loc[time_split != "test"], time_y[time_split != "test"])
    time_test = metrics(time_y[time_split == "test"], recommender.predict_proba(time_x.loc[time_split == "test"])[:, 1])
    info = {
        "dataset": lineage,
        "split": {name: {"samples": int(sum(split == name)), "days": sorted(set(df.timestamp[split == name].dt.strftime("%Y-%m-%d")))} for name in ("train", "validation", "test")},
        "occupancy": {"input_features": OCC_FEATURES, "selected_by": "validation F1 at threshold 0.5", "validation_candidates": validation_scores, "selected": winner, "test": occ_test},
        "recommender": {"input_features": TIME_FEATURES, "method": "Logistic regression predicts whether a candidate future hour has any occupancy; rank the next 24 hours by probability.", "candidate_definition": "hourly bin with >=20 observed source samples; targets and anchors are restricted to the same chronological partition", "counts": {name: {"candidate_hours": int(sum(time_split == name)), "unique_anchors": len({a for a, p in zip(anchors, time_split) if p == name})} for name in ("train", "validation", "test")}, "test": time_test},
        "limits": ["Dataset is from February 2015, with a strong weekday/work-hour pattern; outside-building performance is unknown.", f"Test scores are historical proxy scores after {sensor} resolution quantization, not a validation of live sensor/domain shift.", "The recommender test uses many correlated future-hour candidates from only a handful of independent days.", "A new building needs local labelled calibration before treating predictions as a security guarantee."],
    }
    return info, occ_model, recommender


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("../dataset.csv"))
    parser.add_argument("--output", type=Path, default=Path("models"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    results = {}
    occupancy_models = {}
    recommender_models = {}
    for sensor in ("DHT11", "DHT22"):
        info, occupancy_models[sensor], recommender_models[sensor] = train_sensor(args.data, sensor)
        results[sensor] = info
    # Separate AI use cases: exactly two independently loadable model artifacts.
    # Each artifact contains both sensor profiles for easy DHT22 -> DHT11 switch.
    joblib.dump(occupancy_models, args.output / "occupancy_model.joblib")
    joblib.dump(recommender_models, args.output / "time_recommender_model.joblib")
    (args.output / "report.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
