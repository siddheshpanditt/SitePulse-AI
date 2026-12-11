"""AI Anomaly Detection Engine powered by Scikit-learn Isolation Forest, NumPy, and Pandas."""

import json
import logging
import os
import threading
import uuid
from collections import deque
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from mongodb_client import mongodb_client

logger = logging.getLogger(__name__)

FEATURE_COLUMNS = ["cpu", "memory", "disk", "network_speed", "latency", "failure_rate"]
MIN_BASELINE_SAMPLES = 20


class AnomalyDetector:
    """Multivariate time-series anomaly detector using Isolation Forest on real telemetry."""

    def __init__(self, min_samples=MIN_BASELINE_SAMPLES):
        self._lock = threading.Lock()
        self.min_samples = min_samples
        self.telemetry_window = deque(maxlen=500)
        self.model = None
        self.last_trained_count = 0

        data_dir = os.environ.get("DATA_DIR", "").strip()
        if data_dir:
            os.makedirs(data_dir, exist_ok=True)
            self.anomalies_file = os.path.join(data_dir, "anomalies.json")
        else:
            self.anomalies_file = "anomalies.json"

        self.anomalies = self._load_json()
        self.last_evaluation = {
            "status": "insufficient_data",
            "samples_collected": 0,
            "samples_required": self.min_samples,
            "is_anomaly": False,
            "anomaly_score": 0.0,
            "severity": "none",
            "affected_metrics": [],
            "explanation": f"Collecting baseline telemetry (0/{self.min_samples} samples).",
            "evaluated_at": None,
        }

    def _load_json(self):
        if os.path.exists(self.anomalies_file):
            try:
                with open(self.anomalies_file, "r") as f:
                    d = json.load(f)
                    if isinstance(d, list):
                        return d
            except Exception as e:
                logger.warning(f"Failed to load {self.anomalies_file}: {e}")
        return []

    def _save_json(self):
        try:
            with open(self.anomalies_file, "w") as f:
                json.dump(self.anomalies, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Failed to save {self.anomalies_file}: {e}")

    def _fit_model_locked(self, df):
        self.model = IsolationForest(
            n_estimators=100,
            contamination=0.08,
            random_state=42,
        )
        self.model.fit(df[FEATURE_COLUMNS].values)
        self.last_trained_count = len(df)

    def ingest_and_evaluate(self, cpu, memory, disk, network_speed, latency, failure_rate, org_id=None):
        """Record real telemetry sample and run Isolation Forest anomaly evaluation."""
        sample = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "cpu": float(cpu or 0.0),
            "memory": float(memory or 0.0),
            "disk": float(disk or 0.0),
            "network_speed": float(network_speed or 0.0),
            "latency": float(latency or 0.0),
            "failure_rate": float(failure_rate or 0.0),
        }

        with self._lock:
            self.telemetry_window.append(sample)
            count = len(self.telemetry_window)

            if count < self.min_samples:
                self.last_evaluation = {
                    "status": "insufficient_data",
                    "samples_collected": count,
                    "samples_required": self.min_samples,
                    "is_anomaly": False,
                    "anomaly_score": 0.0,
                    "severity": "none",
                    "affected_metrics": [],
                    "explanation": f"Collecting baseline telemetry ({count}/{self.min_samples} samples needed for Isolation Forest).",
                    "evaluated_at": sample["timestamp"],
                }
                return dict(self.last_evaluation)

            df = pd.DataFrame(list(self.telemetry_window))
            # Train initially and refit periodically every 10 samples on historical window excluding current point
            if self.model is None or (count - self.last_trained_count) >= 10:
                train_df = df.iloc[:-1] if count > self.min_samples else df
                self._fit_model_locked(train_df)

            latest_vec = np.array([[sample[col] for col in FEATURE_COLUMNS]], dtype=float)
            pred = int(self.model.predict(latest_vec)[0])  # -1 = anomaly, 1 = normal
            raw_decision = float(self.model.decision_function(latest_vec)[0])  # negative => more anomalous

            # Normalize raw_decision into a 0..100 anomaly score
            # decision_function typically falls in [-0.35, +0.35]
            normalized_score = round(float(np.clip((0.15 - raw_decision) / 0.45 * 100.0, 0.0, 100.0)), 1)

            # Identify deviating metrics using z-scores against historical baseline
            hist_df = df.iloc[:-1]
            affected = []
            for col in FEATURE_COLUMNS:
                mean_val = float(hist_df[col].mean())
                std_val = float(hist_df[col].std(ddof=0)) or 1e-6
                z_score = (sample[col] - mean_val) / std_val
                if abs(z_score) >= 2.0 and abs(sample[col] - mean_val) > 1.0:
                    affected.append({
                        "metric": col,
                        "current": round(sample[col], 2),
                        "baseline_mean": round(mean_val, 2),
                        "z_score": round(z_score, 2),
                    })

            is_anomaly = pred == -1 and (normalized_score >= 55.0 or len(affected) > 0)
            if not is_anomaly:
                severity = "normal"
            elif normalized_score >= 85.0 or len(affected) >= 3:
                severity = "critical"
            elif normalized_score >= 70.0 or len(affected) >= 2:
                severity = "high"
            else:
                severity = "medium"

            explanation = (
                f"Unusual pattern detected on {', '.join(a['metric'] for a in affected) or 'combined telemetry'}"
                if is_anomaly
                else "Telemetry matches learned baseline operating pattern."
            )

            eval_res = {
                "status": "active",
                "model": "IsolationForest",
                "samples_collected": count,
                "samples_required": self.min_samples,
                "is_anomaly": is_anomaly,
                "anomaly_score": normalized_score,
                "severity": severity,
                "affected_metrics": affected,
                "explanation": explanation,
                "evaluated_at": sample["timestamp"],
            }
            self.last_evaluation = eval_res

        if is_anomaly:
            self._record_anomaly(eval_res, sample, org_id=org_id)

        return eval_res

    def _record_anomaly(self, eval_res, sample, org_id=None):
        record = {
            "id": f"anom_{uuid.uuid4().hex[:10]}",
            "org_id": org_id,
            "detected_at": sample["timestamp"],
            "severity": eval_res["severity"],
            "anomaly_score": eval_res["anomaly_score"],
            "affected_metrics": eval_res["affected_metrics"],
            "explanation": eval_res["explanation"],
            "metrics_snapshot": {col: round(sample[col], 2) for col in FEATURE_COLUMNS},
        }
        with self._lock:
            self.anomalies.insert(0, record)
            self.anomalies = self.anomalies[:200]
            self._save_json()
        if mongodb_client.is_connected():
            try:
                mongodb_client.db.anomalies.insert_one(dict(record))
            except Exception as e:
                logger.warning(f"Failed to persist anomaly to MongoDB: {e}")

    def get_summary(self, org_id=None, limit=30):
        with self._lock:
            history = [
                a for a in self.anomalies
                if not org_id or not a.get("org_id") or a.get("org_id") == org_id
            ][:limit]
            series = list(self.telemetry_window)[-40:]
            current = dict(self.last_evaluation)
        return {
            "current": current,
            "anomalies": history,
            "telemetry_series": series,
        }


anomaly_detector = AnomalyDetector()
