"""Incident Management & Report Persistence: deduplication, assignments, comments, timelines, postmortems & rules."""

import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone

from mongodb_client import mongodb_client

logger = logging.getLogger(__name__)


class IncidentAndReportStore:
    """Manages incidents, postmortems, notification rules, and reports with MongoDB + JSON fallback."""

    def __init__(self):
        self._lock = threading.Lock()
        data_dir = os.environ.get("DATA_DIR", "").strip()
        if data_dir:
            os.makedirs(data_dir, exist_ok=True)
            self.incidents_file = os.path.join(data_dir, "incidents.json")
            self.reports_file = os.path.join(data_dir, "reports.json")
            self.rules_file = os.path.join(data_dir, "notification_rules.json")
        else:
            self.incidents_file = "incidents.json"
            self.reports_file = "reports.json"
            self.rules_file = "notification_rules.json"

        self.incidents = self._load_json(self.incidents_file, default=[])
        self.reports = self._load_json(self.reports_file, default={"daily": [], "weekly": []})
        self.rules = self._load_json(self.rules_file, default=[])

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

    def _persist_incident(self, inc):
        if mongodb_client.is_connected():
            try:
                mongodb_client.insert_incident(inc)
            except Exception as e:
                logger.warning(f"Failed to persist incident to MongoDB: {e}")

    # ------------------------------------------------------------------
    # Incidents with Deduplication, Ownership, Comments & Postmortems
    # ------------------------------------------------------------------
    def record_incident(self, title, message, severity="warning", source="system", status="open", metadata=None, org_id=None):
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            # Deduplicate identical open/acknowledged incident for same source & org
            for existing in self.incidents:
                if (
                    existing.get("source") == source
                    and existing.get("status") in ("open", "acknowledged")
                    and (not org_id or not existing.get("org_id") or existing.get("org_id") == org_id)
                ):
                    existing["occurrences"] = existing.get("occurrences", 1) + 1
                    existing["last_seen"] = now_iso
                    existing["message"] = message
                    existing.setdefault("timeline", []).append({
                        "event": "deduplicated",
                        "actor": "system",
                        "detail": f"Recurring occurrence (#{existing['occurrences']}): {message}",
                        "timestamp": now_iso,
                    })
                    self._save_json(self.incidents_file, self.incidents)
                    self._persist_incident(existing)
                    return existing

            incident = {
                "id": uuid.uuid4().hex[:12],
                "org_id": org_id,
                "title": title,
                "message": message,
                "severity": severity,
                "status": status,  # open | acknowledged | resolved
                "source": source,
                "assigned_to": None,
                "acknowledged_by": None,
                "acknowledged_at": None,
                "occurrences": 1,
                "escalation_level": 1,
                "comments": [],
                "timeline": [
                    {
                        "event": "created",
                        "actor": "system",
                        "detail": f"Incident opened ({severity}): {message}",
                        "timestamp": now_iso,
                    }
                ],
                "postmortem": None,
                "metadata": metadata or {},
                "created_at": now_iso,
                "last_seen": now_iso,
                "resolved_at": now_iso if status == "resolved" else None,
            }
            self.incidents.insert(0, incident)
            self.incidents = self.incidents[:300]
            self._save_json(self.incidents_file, self.incidents)

        self._persist_incident(incident)
        return incident

    def acknowledge_incident(self, incident_id, actor, org_id=None):
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            for inc in self.incidents:
                if inc.get("id") == incident_id:
                    if org_id and inc.get("org_id") and inc.get("org_id") != org_id:
                        return False, "Access denied"
                    inc["status"] = "acknowledged"
                    inc["acknowledged_by"] = actor
                    inc["acknowledged_at"] = now_iso
                    inc.setdefault("timeline", []).append({
                        "event": "acknowledged",
                        "actor": actor,
                        "detail": f"Acknowledged by {actor}",
                        "timestamp": now_iso,
                    })
                    self._save_json(self.incidents_file, self.incidents)
                    self._persist_incident(inc)
                    return True, inc
        return False, "Incident not found"

    def assign_incident(self, incident_id, assignee, actor, org_id=None):
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            for inc in self.incidents:
                if inc.get("id") == incident_id:
                    if org_id and inc.get("org_id") and inc.get("org_id") != org_id:
                        return False, "Access denied"
                    inc["assigned_to"] = assignee
                    inc.setdefault("timeline", []).append({
                        "event": "assigned",
                        "actor": actor,
                        "detail": f"Assigned to {assignee}",
                        "timestamp": now_iso,
                    })
                    self._save_json(self.incidents_file, self.incidents)
                    self._persist_incident(inc)
                    return True, inc
        return False, "Incident not found"

    def add_comment(self, incident_id, author, body, org_id=None):
        now_iso = datetime.now(timezone.utc).isoformat()
        comment = {
            "id": uuid.uuid4().hex[:8],
            "author": author,
            "body": body.strip(),
            "created_at": now_iso,
        }
        with self._lock:
            for inc in self.incidents:
                if inc.get("id") == incident_id:
                    if org_id and inc.get("org_id") and inc.get("org_id") != org_id:
                        return False, "Access denied"
                    inc.setdefault("comments", []).append(comment)
                    inc.setdefault("timeline", []).append({
                        "event": "comment",
                        "actor": author,
                        "detail": body.strip()[:140],
                        "timestamp": now_iso,
                    })
                    self._save_json(self.incidents_file, self.incidents)
                    self._persist_incident(inc)
                    return True, inc
        return False, "Incident not found"

    def generate_postmortem(self, incident_id, actor, org_id=None):
        with self._lock:
            inc = next((i for i in self.incidents if i.get("id") == incident_id), None)
            if not inc:
                return False, "Incident not found"
            if org_id and inc.get("org_id") and inc.get("org_id") != org_id:
                return False, "Access denied"

            created = datetime.fromisoformat(inc["created_at"].replace("Z", "+00:00"))
            resolved_iso = inc.get("resolved_at") or datetime.now(timezone.utc).isoformat()
            resolved = datetime.fromisoformat(resolved_iso.replace("Z", "+00:00"))
            duration_min = round(max(0.0, (resolved - created).total_seconds() / 60.0), 2)

            postmortem = {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "generated_by": actor,
                "summary": f"{inc.get('title')} impacted {inc.get('source')} for {duration_min} minutes ({inc.get('occurrences', 1)} event(s)).",
                "root_cause": inc.get("message"),
                "duration_minutes": duration_min,
                "timeline": inc.get("timeline", []),
                "action_items": [
                    f"Verify automated alert thresholds and escalation rules for {inc.get('source')}.",
                    "Review P95/P99 latency and deployment history around incident window.",
                    "Confirm self-healing recovery verification playbook.",
                ],
            }
            inc["postmortem"] = postmortem
            self._save_json(self.incidents_file, self.incidents)
            self._persist_incident(inc)
            return True, postmortem

    def resolve_source_incidents(self, source):
        resolved_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            for inc in self.incidents:
                if inc.get("source") == source and inc.get("status") != "resolved":
                    inc["status"] = "resolved"
                    inc["resolved_at"] = resolved_at
                    inc.setdefault("timeline", []).append({
                        "event": "resolved",
                        "actor": "system",
                        "detail": "Service check returned healthy; auto-resolved.",
                        "timestamp": resolved_at,
                    })
                    self._persist_incident(inc)
            self._save_json(self.incidents_file, self.incidents)

    def resolve_incident(self, incident_id, actor="user", org_id=None):
        resolved_at = datetime.now(timezone.utc).isoformat()
        found = False
        with self._lock:
            for inc in self.incidents:
                if inc.get("id") == incident_id:
                    if org_id and inc.get("org_id") and inc.get("org_id") != org_id:
                        return False
                    inc["status"] = "resolved"
                    inc["resolved_at"] = resolved_at
                    inc.setdefault("timeline", []).append({
                        "event": "resolved",
                        "actor": actor,
                        "detail": f"Marked resolved by {actor}",
                        "timestamp": resolved_at,
                    })
                    self._persist_incident(inc)
                    found = True
                    break
            if found:
                self._save_json(self.incidents_file, self.incidents)
        return found

    def get_incidents(self, limit=100, org_id=None):
        with self._lock:
            items = [
                dict(i) for i in self.incidents
                if not org_id or not i.get("org_id") or i.get("org_id") == org_id
            ]
        return items[:limit]

    # ------------------------------------------------------------------
    # Configurable Notification Rules
    # ------------------------------------------------------------------
    def list_rules(self, org_id):
        with self._lock:
            return [dict(r) for r in self.rules if r.get("org_id") == org_id]

    def create_rule(self, org_id, actor, payload):
        rule = {
            "id": f"rule_{uuid.uuid4().hex[:8]}",
            "org_id": org_id,
            "name": (payload.get("name") or "Escalation Rule").strip(),
            "min_severity": (payload.get("min_severity") or "warning").lower(),
            "channels": payload.get("channels") or ["email", "webhook"],
            "escalate_after_minutes": int(payload.get("escalate_after_minutes") or 15),
            "enabled": bool(payload.get("enabled", True)),
            "created_by": actor,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self.rules.insert(0, rule)
            self._save_json(self.rules_file, self.rules)
        if mongodb_client.is_connected():
            try:
                mongodb_client.db.notification_rules.insert_one(dict(rule))
            except Exception:
                pass
        return rule

    def delete_rule(self, rule_id, org_id):
        with self._lock:
            before = len(self.rules)
            self.rules = [r for r in self.rules if not (r.get("id") == rule_id and r.get("org_id") == org_id)]
            changed = len(self.rules) != before
            if changed:
                self._save_json(self.rules_file, self.rules)
            return changed

    # ------------------------------------------------------------------
    # Reports (MongoDB + JSON fallback)
    # ------------------------------------------------------------------
    def save_daily_report(self, date_str, uptime_pct, avg_latency, incidents_count, report_data):
        if mongodb_client.is_connected():
            try:
                mongodb_client.insert_daily_report(date_str, uptime_pct, avg_latency, incidents_count, report_data)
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
