import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone

from mongodb_client import mongodb_client

logger = logging.getLogger(__name__)


class IncidentAndReportStore:
    """Manages incidents and reports in MongoDB with automatic local JSON fallback."""

    def __init__(self):
        self._lock = threading.Lock()
        data_dir = os.environ.get("DATA_DIR", "").strip()
        if data_dir:
            os.makedirs(data_dir, exist_ok=True)
            self.incidents_file = os.path.join(data_dir, "incidents.json")
            self.reports_file = os.path.join(data_dir, "reports.json")
        else:
            self.incidents_file = "incidents.json"
            self.reports_file = "reports.json"

        self.incidents = self._load_json(self.incidents_file, default=[])
        self.reports = self._load_json(self.reports_file, default={"daily": [], "weekly": []})

    def _load_json(self, path, default):
        if os.path.exists(path):
            try:
                with open(path, "r") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Failed to load {path}: {e}")
        return default

    def _save_json(self, path, data):
        try:
            with open(path, "w") as f:
                json.dump(data, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Failed to save {path}: {e}")

    # ------------------------------------------------------------------
    # Incidents
    # ------------------------------------------------------------------
    def record_incident(self, title, message, severity="warning", source="system", status="open", metadata=None):
        incident = {
            "id": uuid.uuid4().hex[:12],
            "title": title,
            "message": message,
            "severity": severity,  # critical | warning | info
            "status": status,      # open | resolved
            "source": source,
            "metadata": metadata or {},
            "created_at": datetime.now(timezone.utc).isoformat(),
            "resolved_at": datetime.now(timezone.utc).isoformat() if status == "resolved" else None,
        }

        with self._lock:
            self.incidents.insert(0, incident)
            self.incidents = self.incidents[:200]
            self._save_json(self.incidents_file, self.incidents)

        if mongodb_client.is_connected():
            try:
                mongodb_client.insert_incident(incident)
            except Exception as e:
                logger.warning(f"Failed to persist incident to MongoDB: {e}")

        return incident

    def resolve_source_incidents(self, source):
        resolved_at = datetime.now(timezone.utc).isoformat()
        changed = False
        with self._lock:
            for inc in self.incidents:
                if inc.get("source") == source and inc.get("status") != "resolved":
                    inc["status"] = "resolved"
                    inc["resolved_at"] = resolved_at
                    changed = True
            if changed:
                self._save_json(self.incidents_file, self.incidents)

        if mongodb_client.is_connected():
            try:
                mongodb_client.resolve_incidents_by_source(source, resolved_at)
            except Exception as e:
                logger.warning(f"Failed to resolve incidents in MongoDB: {e}")

    def resolve_incident(self, incident_id):
        resolved_at = datetime.now(timezone.utc).isoformat()
        found = False
        with self._lock:
            for inc in self.incidents:
                if inc.get("id") == incident_id:
                    inc["status"] = "resolved"
                    inc["resolved_at"] = resolved_at
                    found = True
                    break
            if found:
                self._save_json(self.incidents_file, self.incidents)

        if mongodb_client.is_connected():
            try:
                if mongodb_client.update_incident_status(incident_id, "resolved", resolved_at):
                    found = True
            except Exception as e:
                logger.warning(f"Failed to resolve incident in MongoDB: {e}")

        return found

    def get_incidents(self, limit=100):
        if mongodb_client.is_connected():
            try:
                docs = mongodb_client.get_incidents(limit=limit)
                cleaned = []
                for d in docs:
                    item = dict(d)
                    item.pop("created_at_dt", None)
                    cleaned.append(item)
                if cleaned:
                    return cleaned
            except Exception as e:
                logger.warning(f"Failed to fetch incidents from MongoDB: {e}")

        with self._lock:
            return list(self.incidents[:limit])

    # ------------------------------------------------------------------
    # Reports (Local JSON fallback alongside MongoDB)
    # ------------------------------------------------------------------
    def save_daily_report(self, date_str, uptime_pct, avg_latency, incidents_count, report_data):
        if mongodb_client.is_connected():
            try:
                mongodb_client.insert_daily_report(
                    date_str, uptime_pct, avg_latency, incidents_count, report_data
                )
            except Exception as e:
                logger.warning(f"Failed to save daily report to MongoDB: {e}")

        entry = {
            "id": date_str,
            "date": date_str,
            "uptime_percentage": round(uptime_pct, 2),
            "avg_latency": round(avg_latency, 2),
            "incidents": incidents_count,
            "report_data": report_data,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            daily = [r for r in self.reports.get("daily", []) if r.get("date") != date_str]
            daily.insert(0, entry)
            self.reports["daily"] = daily[:60]
            self._save_json(self.reports_file, self.reports)
        return entry

    def save_weekly_report(self, week_start, week_end, report_data):
        if mongodb_client.is_connected():
            try:
                mongodb_client.insert_weekly_report(week_start, week_end, report_data)
            except Exception as e:
                logger.warning(f"Failed to save weekly report to MongoDB: {e}")

        entry = {
            "id": f"{week_start}_{week_end}",
            "week_start": week_start,
            "week_end": week_end,
            "report_data": report_data,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            weekly = self.reports.get("weekly", [])
            weekly.insert(0, entry)
            self.reports["weekly"] = weekly[:20]
            self._save_json(self.reports_file, self.reports)
        return entry

    def get_daily_reports(self):
        if mongodb_client.is_connected():
            try:
                reports = mongodb_client.get_daily_reports()
                return [
                    {
                        "id": str(r["_id"]),
                        "date": r["date"],
                        "uptime_percentage": r["uptime_percentage"],
                        "avg_latency": r["avg_latency"],
                        "incidents": r["incidents"],
                        "report_data": r.get("report_data", {}),
                        "created_at": r["created_at"].isoformat(),
                    }
                    for r in reports
                ]
            except Exception as e:
                logger.warning(f"Failed to read daily reports from MongoDB: {e}")

        with self._lock:
            return list(self.reports.get("daily", []))

    def get_daily_report_by_id(self, report_id):
        if mongodb_client.is_connected():
            try:
                report = mongodb_client.get_daily_report_by_id(report_id)
                if report:
                    return report.get("report_data", report)
            except Exception as e:
                logger.warning(f"Failed to read report {report_id} from MongoDB: {e}")

        with self._lock:
            for r in self.reports.get("daily", []):
                if r.get("id") == report_id or r.get("date") == report_id:
                    return r.get("report_data", r)
        return None

    def get_weekly_reports(self):
        if mongodb_client.is_connected():
            try:
                reports = mongodb_client.get_weekly_reports()
                return [
                    {
                        "id": str(r["_id"]),
                        "week_start": r["week_start"],
                        "week_end": r["week_end"],
                        "report_data": r["report_data"],
                        "created_at": r["created_at"].isoformat(),
                    }
                    for r in reports
                ]
            except Exception as e:
                logger.warning(f"Failed to read weekly reports from MongoDB: {e}")

        with self._lock:
            return list(self.reports.get("weekly", []))


incident_store = IncidentAndReportStore()
