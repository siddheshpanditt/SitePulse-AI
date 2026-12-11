import logging
import os
from datetime import datetime, timedelta, timezone

import certifi
from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, MongoClient
from werkzeug.security import generate_password_hash

logger = logging.getLogger(__name__)


class MongoDBClient:
    """MongoDB persistence client with connection pooling and safe fallback status."""

    def __init__(self):
        self.connection_string = os.environ.get("MONGODB_URI", "").strip()
        self.database_name = os.environ.get("MONGODB_DATABASE", "sitepulse_ai").strip() or "sitepulse_ai"
        self.client = None
        self.db = None
        self._connected = False
        self._last_error = None

    def is_configured(self):
        return bool(self.connection_string)

    def is_connected(self):
        return self._connected and self.db is not None

    def get_storage_status(self):
        if self.is_connected():
            return {
                "mode": "mongodb",
                "label": "MongoDB Connected",
                "configured": True,
                "connected": True,
                "database": self.database_name,
                "error": None,
            }
        return {
            "mode": "local_json",
            "label": "Local Fallback",
            "configured": self.is_configured(),
            "connected": False,
            "database": None,
            "error": self._last_error,
        }

    def connect(self):
        """Establish pooled MongoDB connection; falls back gracefully on failure."""
        if self._connected and self.db is not None:
            return True

        self.connection_string = os.environ.get("MONGODB_URI", "").strip()
        self.database_name = os.environ.get("MONGODB_DATABASE", "sitepulse_ai").strip() or "sitepulse_ai"

        if not self.connection_string:
            self._connected = False
            self._last_error = None
            return False

        try:
            client_kwargs = {
                "maxPoolSize": 20,
                "minPoolSize": 1,
                "serverSelectionTimeoutMS": 5000,
                "connectTimeoutMS": 5000,
                "socketTimeoutMS": 10000,
            }
            if "mongodb+srv://" in self.connection_string or "tls=true" in self.connection_string.lower() or "ssl=true" in self.connection_string.lower():
                client_kwargs["tlsCAFile"] = certifi.where()

            self.client = MongoClient(self.connection_string, **client_kwargs)
            self.db = self.client[self.database_name]
            self.client.admin.command("ping")
            self._connected = True
            self._last_error = None
            logger.info(f"Connected to MongoDB database: {self.database_name}")
            self.init_collections()
            return True
        except Exception as e:
            self._connected = False
            self.db = None
            self._last_error = str(e)
            logger.warning(f"MongoDB connection failed, using local JSON fallback: {e}")
            return False

    def ensure_connected(self):
        if not self.is_connected():
            if not self.connect():
                raise RuntimeError(self._last_error or "MONGODB_URI environment variable not set")

    def init_collections(self):
        """Ensure collections, indexes, and default admin user exist."""
        collections = [
            "users",
            "organizations",
            "invitations",
            "api_keys",
            "audit_logs",
            "monitors",
            "api_tests",
            "check_history",
            "incidents",
            "anomalies",
            "app_logs",
            "healing_audit",
            "distributed_agents",
            "otel_spans",
            "deployments",
            "notification_rules",
            "daily_reports",
            "weekly_reports",
            "actions",
            "alerts",
            "transactions",
            "balance_history",
        ]
        existing = set(self.db.list_collection_names())
        for collection in collections:
            if collection not in existing:
                self.db.create_collection(collection)

        # Indexes
        self.db.users.create_index([("username", ASCENDING)], unique=True)
        self.db.organizations.create_index([("id", ASCENDING)], unique=True)
        self.db.organizations.create_index([("slug", ASCENDING)], unique=True)
        self.db.api_keys.create_index([("key_hash", ASCENDING)], unique=True)
        self.db.api_keys.create_index([("org_id", ASCENDING)])
        self.db.audit_logs.create_index([("org_id", ASCENDING), ("timestamp", DESCENDING)])
        self.db.monitors.create_index([("url", ASCENDING)], unique=True)
        self.db.monitors.create_index([("org_id", ASCENDING)])
        self.db.api_tests.create_index([("org_id", ASCENDING), ("id", ASCENDING)])
        self.db.check_history.create_index([("url", ASCENDING), ("checked_at", DESCENDING)])
        self.db.check_history.create_index([("checked_at", DESCENDING)])
        self.db.incidents.create_index([("org_id", ASCENDING), ("created_at_dt", DESCENDING)])
        self.db.incidents.create_index([("status", ASCENDING), ("source", ASCENDING)])
        self.db.anomalies.create_index([("org_id", ASCENDING), ("detected_at", DESCENDING)])
        self.db.app_logs.create_index([("org_id", ASCENDING), ("timestamp", DESCENDING)])
        self.db.healing_audit.create_index([("org_id", ASCENDING), ("created_at", DESCENDING)])
        self.db.distributed_agents.create_index([("org_id", ASCENDING), ("agent_id", ASCENDING)])
        self.db.otel_spans.create_index([("org_id", ASCENDING), ("timestamp", DESCENDING)])
        self.db.deployments.create_index([("org_id", ASCENDING), ("deployed_at", DESCENDING)])
        self.db.daily_reports.create_index([("date", ASCENDING)], unique=True)
        self.db.weekly_reports.create_index([("week_start", DESCENDING)])
        self.db.actions.create_index([("created_at", DESCENDING)])
        self.db.alerts.create_index([("created_at", DESCENDING)])
        self.db.transactions.create_index([("created_at", DESCENDING)])
        self.db.balance_history.create_index([("checked_at", DESCENDING)])

        # Optional bootstrap admin user only if explicitly configured via env vars
        admin_user = os.environ.get("ADMIN_USERNAME", "").strip()
        admin_pass = os.environ.get("ADMIN_PASSWORD", "").strip()
        if admin_user and admin_pass and not self.db.users.find_one({"username": admin_user}):
            self.db.users.insert_one({
                "username": admin_user,
                "password_hash": generate_password_hash(admin_pass),
                "email": os.environ.get("ADMIN_EMAIL", "admin@sitepulse.ai"),
                "role": "admin",
                "created_at": datetime.now(timezone.utc),
                "last_login": None,
            })
            logger.info(f"Bootstrap admin user '{admin_user}' initialized in MongoDB")

    # ------------------------------------------------------------------
    # Users
    # ------------------------------------------------------------------
    def get_user(self, username):
        self.ensure_connected()
        return self.db.users.find_one({"username": username})

    def create_user(self, username, password_hash, email="", role="user"):
        self.ensure_connected()
        doc = {
            "username": username,
            "password_hash": password_hash,
            "email": email,
            "role": role,
            "created_at": datetime.now(timezone.utc),
            "last_login": None,
        }
        self.db.users.insert_one(doc)
        return doc

    def update_last_login(self, username):
        self.ensure_connected()
        self.db.users.update_one(
            {"username": username},
            {"$set": {"last_login": datetime.now(timezone.utc)}},
        )

    # ------------------------------------------------------------------
    # Monitors & Check History
    # ------------------------------------------------------------------
    def upsert_monitor(self, monitor_data):
        self.ensure_connected()
        payload = dict(monitor_data)
        payload["updated_at"] = datetime.now(timezone.utc)
        self.db.monitors.replace_one({"url": payload["url"]}, payload, upsert=True)
        return payload

    def get_monitors(self, user_id=None):
        self.ensure_connected()
        query = {"user_id": user_id} if user_id and user_id != "all" else {}
        return list(self.db.monitors.find(query, {"_id": 0}).sort("added_at", ASCENDING))

    def get_monitor(self, url):
        self.ensure_connected()
        return self.db.monitors.find_one({"url": url}, {"_id": 0})

    def delete_monitor(self, url):
        self.ensure_connected()
        res = self.db.monitors.delete_one({"url": url})
        return res.deleted_count > 0

    def rename_or_replace_monitor(self, old_url, monitor_data):
        self.ensure_connected()
        if old_url != monitor_data["url"]:
            self.db.monitors.delete_one({"url": old_url})
        return self.upsert_monitor(monitor_data)

    def insert_check_history(self, url, check_record):
        self.ensure_connected()
        doc = dict(check_record)
        doc["url"] = url
        doc["checked_at_dt"] = datetime.now(timezone.utc)
        self.db.check_history.insert_one(doc)

    def get_check_history(self, url=None, limit=50):
        self.ensure_connected()
        query = {"url": url} if url else {}
        return list(
            self.db.check_history.find(query, {"_id": 0})
            .sort("checked_at_dt", DESCENDING)
            .limit(limit)
        )

    # ------------------------------------------------------------------
    # Incidents & Alerts
    # ------------------------------------------------------------------
    def insert_incident(self, incident):
        self.ensure_connected()
        doc = dict(incident)
        doc.setdefault("created_at_dt", datetime.now(timezone.utc))
        self.db.incidents.replace_one({"id": doc["id"]}, doc, upsert=True)
        return doc

    def get_incidents(self, limit=100):
        self.ensure_connected()
        return list(
            self.db.incidents.find({}, {"_id": 0})
            .sort("created_at_dt", DESCENDING)
            .limit(limit)
        )

    def update_incident_status(self, incident_id, status, resolved_at=None):
        self.ensure_connected()
        update = {"$set": {"status": status}}
        if resolved_at:
            update["$set"]["resolved_at"] = resolved_at
        res = self.db.incidents.update_one({"id": incident_id}, update)
        return res.matched_count > 0

    def resolve_incidents_by_source(self, source, resolved_at):
        self.ensure_connected()
        self.db.incidents.update_many(
            {"source": source, "status": {"$ne": "resolved"}},
            {"$set": {"status": "resolved", "resolved_at": resolved_at}},
        )

    def insert_alert(self, alert_data):
        self.ensure_connected()
        doc = dict(alert_data)
        doc.setdefault("created_at", datetime.now(timezone.utc))
        self.db.alerts.insert_one(doc)

    # ------------------------------------------------------------------
    # Reports & Actions
    # ------------------------------------------------------------------
    def insert_daily_report(self, date, uptime_percentage, avg_latency, incidents, report_data):
        self.ensure_connected()
        return self.db.daily_reports.replace_one(
            {"date": date},
            {
                "date": date,
                "uptime_percentage": uptime_percentage,
                "avg_latency": avg_latency,
                "incidents": incidents,
                "report_data": report_data,
                "created_at": datetime.now(timezone.utc),
            },
            upsert=True,
        )

    def insert_weekly_report(self, week_start, week_end, report_data):
        self.ensure_connected()
        return self.db.weekly_reports.insert_one(
            {
                "week_start": week_start,
                "week_end": week_end,
                "report_data": report_data,
                "created_at": datetime.now(timezone.utc),
            }
        )

    def insert_action(self, action_type, status, message):
        self.ensure_connected()
        return self.db.actions.insert_one(
            {
                "action_type": action_type,
                "status": status,
                "message": message,
                "created_at": datetime.now(timezone.utc),
            }
        )

    def insert_transaction(self, transaction_type, amount, balance_after, description, transaction_id=None):
        self.ensure_connected()
        return self.db.transactions.insert_one(
            {
                "transaction_type": transaction_type,
                "amount": amount,
                "balance_after": balance_after,
                "description": description,
                "transaction_id": transaction_id,
                "created_at": datetime.now(timezone.utc),
            }
        )

    def insert_balance_history(self, balance):
        self.ensure_connected()
        return self.db.balance_history.insert_one(
            {
                "balance": balance,
                "checked_at": datetime.now(timezone.utc),
            }
        )

    def get_daily_reports(self, limit=30):
        self.ensure_connected()
        return list(self.db.daily_reports.find().sort("date", DESCENDING).limit(limit))

    def get_weekly_reports(self, limit=10):
        self.ensure_connected()
        return list(self.db.weekly_reports.find().sort("week_start", DESCENDING).limit(limit))

    def get_daily_report_by_id(self, report_id):
        self.ensure_connected()
        return self.db.daily_reports.find_one({"_id": ObjectId(report_id)})

    def get_transactions(self, days=30):
        self.ensure_connected()
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
        return list(
            self.db.transactions.find({"created_at": {"$gte": cutoff_date}}).sort("created_at", DESCENDING)
        )

    def get_balance_history(self, days=7):
        self.ensure_connected()
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
        return list(
            self.db.balance_history.find({"checked_at": {"$gte": cutoff_date}}).sort("checked_at", ASCENDING)
        )


# Global instance
mongodb_client = MongoDBClient()
