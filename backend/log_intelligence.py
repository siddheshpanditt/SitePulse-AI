"""Centralized AI Log Intelligence: ingestion, severity classification, error grouping, and LLM explanations."""

import hashlib
import json
import logging
import os
import re
import threading
import uuid
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta, timezone

import requests

from mongodb_client import mongodb_client
from security import redact_secrets

logger = logging.getLogger(__name__)

VALID_SEVERITIES = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
VALID_SOURCES = {"application", "server", "api", "exception", "database", "container"}


def _normalize_signature(message):
    msg = re.sub(r"\b[0-9a-f]{8}-[0-9a-f-]{27}\b", "<UUID>", message, flags=re.IGNORECASE)
    msg = re.sub(r"\b\d{1,3}(\.\d{1,3}){3}\b", "<IP>", msg)
    msg = re.sub(r"\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}:\d{2}(\.\d+)?Z?", "<TS>", msg)
    msg = re.sub(r"\b\d+\b", "<N>", msg)
    return msg[:180]


class LogIntelligenceEngine:
    """Collects, classifies, groups, and explains centralized infrastructure & application logs."""

    def __init__(self):
        self._lock = threading.Lock()
        self.logs = deque(maxlen=1500)
        data_dir = os.environ.get("DATA_DIR", "").strip()
        if data_dir:
            os.makedirs(data_dir, exist_ok=True)
            self.logs_file = os.path.join(data_dir, "app_logs.json")
        else:
            self.logs_file = "app_logs.json"
        self._load_initial()

    def _load_initial(self):
        if os.path.exists(self.logs_file):
            try:
                with open(self.logs_file, "r") as f:
                    items = json.load(f)
                    if isinstance(items, list):
                        for item in items[-500:]:
                            self.logs.append(item)
            except Exception:
                pass

    def _save_json(self):
        try:
            with open(self.logs_file, "w") as f:
                json.dump(list(self.logs)[-400:], f, indent=2, default=str)
        except Exception:
            pass

    def classify_severity(self, message, provided=None):
        if provided and provided.upper() in VALID_SEVERITIES:
            return provided.upper()
        low = (message or "").lower()
        if any(k in low for k in ("critical", "fatal", "oomkilled", "panic", "crash")):
            return "CRITICAL"
        if any(k in low for k in ("exception", "traceback", "error", "failed", "500", "timeout", "refused")):
            return "ERROR"
        if any(k in low for k in ("warn", "degraded", "slow", "retry", "high cpu", "high memory")):
            return "WARNING"
        return "INFO"

    def ingest(self, message, service="backend", source="application", severity=None, stack_trace=None, org_id=None, metadata=None):
        """Ingest and redact a log entry, compute grouping fingerprint, and persist."""
        safe_msg = redact_secrets(message or "")
        safe_trace = redact_secrets(stack_trace) if stack_trace else None
        lvl = self.classify_severity(safe_msg, severity)
        src = source if source in VALID_SOURCES else "application"
        sig = _normalize_signature(safe_msg)
        group_id = hashlib.sha256(f"{service}:{src}:{sig}".encode("utf-8")).hexdigest()[:12]

        entry = {
            "id": f"log_{uuid.uuid4().hex[:10]}",
            "org_id": org_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "service": (service or "backend").strip(),
            "source": src,
            "severity": lvl,
            "message": safe_msg,
            "stack_trace": safe_trace,
            "group_id": group_id,
            "signature": sig,
            "metadata": metadata or {},
        }

        with self._lock:
            self.logs.append(entry)
            self._save_json()

        if mongodb_client.is_connected():
            try:
                mongodb_client.db.app_logs.insert_one(dict(entry))
            except Exception:
                pass

        return entry

    def query(self, org_id=None, search="", severity=None, service=None, source=None, hours=24, limit=200):
        cutoff = datetime.now(timezone.utc) - timedelta(hours=max(1, int(hours or 24)))
        q = (search or "").lower().strip()
        sev = (severity or "").upper().strip()
        svc = (service or "").lower().strip()
        src = (source or "").lower().strip()

        with self._lock:
            items = list(self.logs)

        filtered = []
        for item in reversed(items):
            if org_id and item.get("org_id") and item.get("org_id") != org_id:
                continue
            try:
                ts = datetime.fromisoformat(item["timestamp"].replace("Z", "+00:00"))
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if ts < cutoff:
                    continue
            except Exception:
                pass
            if sev and sev != "ALL" and item.get("severity") != sev:
                continue
            if svc and svc != "all" and item.get("service", "").lower() != svc:
                continue
            if src and src != "all" and item.get("source", "").lower() != src:
                continue
            if q and q not in item.get("message", "").lower() and q not in (item.get("stack_trace") or "").lower():
                continue
            filtered.append(item)
            if len(filtered) >= limit:
                break

        return filtered

    def get_error_groups(self, org_id=None, hours=24):
        """Group duplicate errors and detect recurring failures."""
        items = self.query(org_id=org_id, hours=hours, limit=1000)
        groups = defaultdict(list)
        for item in items:
            if item.get("severity") in ("ERROR", "CRITICAL", "WARNING"):
                groups[item["group_id"]].append(item)

        grouped = []
        for gid, entries in groups.items():
            latest = entries[0]
            grouped.append({
                "group_id": gid,
                "service": latest["service"],
                "source": latest["source"],
                "severity": latest["severity"],
                "signature": latest["signature"],
                "sample_message": latest["message"],
                "stack_trace": latest.get("stack_trace"),
                "count": len(entries),
                "recurring": len(entries) >= 3,
                "first_seen": entries[-1]["timestamp"],
                "last_seen": latest["timestamp"],
            })
        grouped.sort(key=lambda g: g["count"], reverse=True)
        return grouped

    def get_error_frequency(self, org_id=None, hours=24):
        items = self.query(org_id=org_id, hours=hours, limit=1000)
        buckets = Counter()
        sev_counts = Counter()
        for item in items:
            sev_counts[item.get("severity", "INFO")] += 1
            if item.get("severity") in ("ERROR", "CRITICAL", "WARNING"):
                hour_key = item.get("timestamp", "")[:13] + ":00"
                buckets[hour_key] += 1
        timeline = [{"bucket": k, "count": v} for k, v in sorted(buckets.items())]
        return {"timeline": timeline, "severity_counts": dict(sev_counts)}

    def explain_log_group(self, group_id, org_id=None):
        """Provide AI-powered (or deterministic fallback) root-cause explanation with secret redaction."""
        groups = self.get_error_groups(org_id=org_id, hours=168)
        target = next((g for g in groups if g["group_id"] == group_id), None)
        if not target:
            return {"error": "Error group not found"}

        safe_sample = redact_secrets(target["sample_message"])
        safe_trace = redact_secrets(target.get("stack_trace") or "")

        llm_key = os.environ.get("LLM_API_KEY", "").strip()
        llm_url = os.environ.get("LLM_API_URL", "https://api.openai.com/v1/chat/completions").strip()
        llm_model = os.environ.get("LLM_MODEL", "gpt-4o-mini").strip()

        if llm_key:
            try:
                prompt = (
                    "Analyze this sanitized production log group and provide: (1) concise root cause, "
                    "(2) impact, and (3) concrete remediation steps.\n"
                    f"Service: {target['service']} ({target['source']})\n"
                    f"Severity: {target['severity']}, Occurrences: {target['count']}\n"
                    f"Message: {safe_sample}\n"
                    f"Stack trace: {safe_trace[:1000]}"
                )
                resp = requests.post(
                    llm_url,
                    headers={"Authorization": f"Bearer {llm_key}", "Content-Type": "application/json"},
                    json={
                        "model": llm_model,
                        "messages": [
                            {"role": "system", "content": "You are a Staff SRE analyzing sanitized production logs."},
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": 0.2,
                        "max_tokens": 350,
                    },
                    timeout=12,
                )
                if resp.status_code == 200:
                    text = resp.json()["choices"][0]["message"]["content"]
                    return {
                        "provider": "llm",
                        "model": llm_model,
                        "group_id": group_id,
                        "explanation": redact_secrets(text),
                        "recommendations": [],
                    }
            except Exception as e:
                logger.warning(f"LLM log explanation failed, using deterministic analyzer: {e}")

        # Deterministic stack-trace & signature root cause analyzer
        low = f"{safe_sample} {safe_trace}".lower()
        if "timeout" in low or "timed out" in low:
            cause = "Upstream network or dependency timeout."
            recs = ["Increase upstream timeout budget or add circuit breaker", "Inspect regional latency in Distributed Monitoring", "Check target service load"]
        elif "ssl" in low or "certificate" in low or "tls" in low:
            cause = "TLS/SSL handshake or certificate verification failure."
            recs = ["Inspect SSL certificate expiration & chain in Monitors", "Verify outbound network access / firewall rules"]
        elif "mongo" in low or "database" in low or "pymongo" in low:
            cause = "Database connectivity or query execution failure."
            recs = ["Verify MongoDB Atlas network whitelist (0.0.0.0/0)", "Check connection pool saturation and index coverage"]
        elif "memory" in low or "oom" in low:
            cause = "Memory pressure or OOM termination detected."
            recs = ["Inspect container memory limits in Docker Monitoring", "Run cache cleanup / garbage collection in Self-Healing"]
        else:
            cause = f"Recurring {target['severity']} pattern in {target['service']} ({target['count']} occurrences)."
            recs = ["Review recent deployment changes in Deployments", "Inspect related OpenTelemetry spans for failing downstream dependencies"]

        return {
            "provider": "deterministic_analyzer",
            "group_id": group_id,
            "explanation": cause,
            "recommendations": recs,
        }


log_intelligence = LogIntelligenceEngine()
