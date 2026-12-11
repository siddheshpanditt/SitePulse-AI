"""Deployment Intelligence: release tracking, pre/post health comparison, regression detection & rollbacks."""

import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone

from mongodb_client import mongodb_client

logger = logging.getLogger(__name__)


class DeploymentTracker:
    """Tracks releases across environments and correlates latency/error regressions."""

    def __init__(self):
        self._lock = threading.Lock()
        data_dir = os.environ.get("DATA_DIR", "").strip()
        if data_dir:
            os.makedirs(data_dir, exist_ok=True)
            self.dep_file = os.path.join(data_dir, "deployments.json")
        else:
            self.dep_file = "deployments.json"
        self.deployments = self._load_json()

    def _load_json(self):
        if os.path.exists(self.dep_file):
            try:
                with open(self.dep_file, "r") as f:
                    d = json.load(f)
                    if isinstance(d, list):
                        return d
            except Exception:
                pass
        return []

    def _save_json(self):
        try:
            with open(self.dep_file, "w") as f:
                json.dump(self.deployments[:200], f, indent=2, default=str)
        except Exception:
            pass

    def record_deployment(self, org_id, actor, payload, current_metrics, recent_error_count=0):
        version = (payload.get("version") or "").strip()
        if not version:
            return False, "Deployment version is required"

        service = (payload.get("service") or "sitepulse-api").strip()
        environment = (payload.get("environment") or "production").strip().lower()
        status = (payload.get("status") or "deployed").strip().lower()

        pre_latency = float(payload.get("pre_latency_ms") or current_metrics.get("latency", 0))
        post_latency = float(payload.get("post_latency_ms") or current_metrics.get("latency", 0))
        latency_delta = round(post_latency - pre_latency, 2)
        errors_after = int(payload.get("errors_after", recent_error_count))

        regression_detected = (latency_delta > 300) or (errors_after >= 3)

        dep = {
            "id": f"dep_{uuid.uuid4().hex[:10]}",
            "org_id": org_id,
            "version": version,
            "environment": environment,
            "service": service,
            "status": status,
            "notes": (payload.get("notes") or "").strip(),
            "deployed_by": actor,
            "deployed_at": datetime.now(timezone.utc).isoformat(),
            "pre_health": {
                "latency_ms": pre_latency,
                "cpu_pct": current_metrics.get("cpu_usage", 0),
                "memory_pct": current_metrics.get("memory_usage", 0),
            },
            "post_health": {
                "latency_ms": post_latency,
                "errors_after": errors_after,
            },
            "latency_delta_ms": latency_delta,
            "regression_detected": regression_detected,
            "rolled_back_at": None,
            "rolled_back_by": None,
        }

        with self._lock:
            self.deployments.insert(0, dep)
            self.deployments = self.deployments[:200]
            self._save_json()
        if mongodb_client.is_connected():
            try:
                mongodb_client.db.deployments.insert_one(dict(dep))
            except Exception:
                pass
        return True, dep

    def evaluate_post_deploy(self, dep_id, org_id, current_latency_ms, errors_after):
        with self._lock:
            for d in self.deployments:
                if d.get("id") == dep_id and (not org_id or d.get("org_id") == org_id):
                    pre_lat = float(d["pre_health"].get("latency_ms", 0))
                    delta = round(float(current_latency_ms) - pre_lat, 2)
                    d["post_health"] = {"latency_ms": round(float(current_latency_ms), 2), "errors_after": int(errors_after)}
                    d["latency_delta_ms"] = delta
                    d["regression_detected"] = (delta > 300) or (int(errors_after) >= 3)
                    self._save_json()
                    if mongodb_client.is_connected():
                        try:
                            mongodb_client.db.deployments.replace_one({"id": dep_id}, dict(d), upsert=True)
                        except Exception:
                            pass
                    return True, d
        return False, "Deployment not found"

    def rollback_deployment(self, dep_id, org_id, actor):
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            for d in self.deployments:
                if d.get("id") == dep_id and (not org_id or d.get("org_id") == org_id):
                    d["status"] = "rolled_back"
                    d["rolled_back_at"] = now_iso
                    d["rolled_back_by"] = actor
                    self._save_json()
                    if mongodb_client.is_connected():
                        try:
                            mongodb_client.db.deployments.replace_one({"id": dep_id}, dict(d), upsert=True)
                        except Exception:
                            pass
                    return True, d
        return False, "Deployment not found"

    def list_deployments(self, org_id, limit=50):
        with self._lock:
            items = [
                dict(d) for d in self.deployments
                if not org_id or not d.get("org_id") or d.get("org_id") == org_id
            ]
        return items[:limit]


deployment_tracker = DeploymentTracker()
