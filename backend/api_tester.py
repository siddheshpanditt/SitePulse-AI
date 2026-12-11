"""API Testing Engine: supports GET/POST/PUT/PATCH/DELETE, headers, query params, JSON bodies, auth & assertions."""

import json
import logging
import os
import threading
import time
import uuid
from datetime import datetime, timezone

import requests

from mongodb_client import mongodb_client
from security import revalidate_dns_before_connect, validate_safe_url

logger = logging.getLogger(__name__)

ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


class APITesterEngine:
    """Executes and schedules API endpoint tests with request/response validation and SSRF protection."""

    def __init__(self):
        self._lock = threading.Lock()
        data_dir = os.environ.get("DATA_DIR", "").strip()
        if data_dir:
            os.makedirs(data_dir, exist_ok=True)
            self.tests_file = os.path.join(data_dir, "api_tests.json")
        else:
            self.tests_file = "api_tests.json"
        self.tests = self._load_json()

    def _load_json(self):
        if os.path.exists(self.tests_file):
            try:
                with open(self.tests_file, "r") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
            except Exception as e:
                logger.warning(f"Failed to load {self.tests_file}: {e}")
        return {}

    def _save_json(self):
        try:
            with open(self.tests_file, "w") as f:
                json.dump(self.tests, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Failed to save {self.tests_file}: {e}")

    def sync_from_db(self):
        if not mongodb_client.is_connected():
            return
        try:
            docs = list(mongodb_client.db.api_tests.find({}, {"_id": 0}))
            if docs:
                with self._lock:
                    for d in docs:
                        self.tests[d["id"]] = d
                    self._save_json()
        except Exception as e:
            logger.warning(f"Failed to sync API tests: {e}")

    def _persist_test(self, test_obj):
        with self._lock:
            self.tests[test_obj["id"]] = test_obj
            self._save_json()
        if mongodb_client.is_connected():
            try:
                mongodb_client.db.api_tests.replace_one({"id": test_obj["id"]}, dict(test_obj), upsert=True)
            except Exception as e:
                logger.warning(f"Failed to save API test to MongoDB: {e}")

    def execute_request(self, config):
        """Run a single HTTP API test against an SSRF-validated URL."""
        method = (config.get("method") or "GET").strip().upper()
        if method not in ALLOWED_METHODS:
            return {"success": False, "passed": False, "error": f"Unsupported HTTP method: {method}"}

        ok, safe_or_err, _ = validate_safe_url(config.get("url"), resolve_dns=True)
        if not ok:
            return {"success": False, "passed": False, "error": safe_or_err}

        url = safe_or_err
        headers = dict(config.get("headers") or {})
        query_params = dict(config.get("query_params") or {})
        body = config.get("body")
        auth_type = (config.get("auth_type") or "none").lower()
        auth_token = (config.get("auth_token") or "").strip()
        expected_status = int(config.get("expected_status") or 200)
        expected_json_key = (config.get("expected_json_key") or "").strip()
        expected_text = (config.get("expected_text") or "").strip()

        if auth_type == "bearer" and auth_token:
            headers["Authorization"] = f"Bearer {auth_token}"
        elif auth_type == "apikey" and auth_token:
            headers.setdefault("X-API-Key", auth_token)

        req_kwargs = {
            "method": method,
            "url": url,
            "headers": headers,
            "params": query_params,
            "timeout": 12,
            "allow_redirects": False,
        }
        if method in ("POST", "PUT", "PATCH") and body not in (None, ""):
            if isinstance(body, (dict, list)):
                req_kwargs["json"] = body
            else:
                try:
                    req_kwargs["json"] = json.loads(body)
                except Exception:
                    req_kwargs["data"] = str(body)

        checked_at = datetime.now(timezone.utc).isoformat()
        try:
            url, _ = revalidate_dns_before_connect(url)
            req_kwargs["url"] = url
            start = time.time()
            resp = requests.request(**req_kwargs)
            latency_ms = round((time.time() - start) * 1000, 2)

            assertions = []
            passed = True

            status_ok = resp.status_code == expected_status
            assertions.append({
                "check": f"Status == {expected_status}",
                "passed": status_ok,
                "actual": resp.status_code,
            })
            if not status_ok:
                passed = False

            if expected_text:
                text_ok = expected_text in (resp.text or "")
                assertions.append({"check": f"Body contains '{expected_text}'", "passed": text_ok})
                if not text_ok:
                    passed = False

            if expected_json_key:
                key_ok = False
                try:
                    parsed_json = resp.json()
                    key_ok = self._has_nested_key(parsed_json, expected_json_key)
                except Exception:
                    key_ok = False
                assertions.append({"check": f"JSON key '{expected_json_key}' exists", "passed": key_ok})
                if not key_ok:
                    passed = False

            return {
                "success": True,
                "passed": passed,
                "status_code": resp.status_code,
                "latency_ms": latency_ms,
                "assertions": assertions,
                "response_preview": (resp.text or "")[:1200],
                "response_headers": dict(list(resp.headers.items())[:15]),
                "checked_at": checked_at,
                "error": None,
            }
        except Exception as e:
            return {
                "success": False,
                "passed": False,
                "status_code": 0,
                "latency_ms": 0.0,
                "assertions": [],
                "response_preview": "",
                "response_headers": {},
                "checked_at": checked_at,
                "error": str(e),
            }

    def _has_nested_key(self, data, dotted_key):
        cur = data
        for part in dotted_key.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return False
        return True

    def create_test(self, org_id, actor, payload):
        name = (payload.get("name") or "").strip() or f"{payload.get('method', 'GET')} Test"
        ok, safe_or_err, _ = validate_safe_url(payload.get("url"), resolve_dns=True)
        if not ok:
            return False, safe_or_err

        method = (payload.get("method") or "GET").strip().upper()
        if method not in ALLOWED_METHODS:
            return False, f"Unsupported method: {method}"

        try:
            interval = max(30, min(86400, int(payload.get("schedule_interval") or 300)))
        except (TypeError, ValueError):
            interval = 300

        test_obj = {
            "id": f"apitest_{uuid.uuid4().hex[:10]}",
            "org_id": org_id,
            "created_by": actor,
            "name": name,
            "method": method,
            "url": safe_or_err,
            "headers": payload.get("headers") or {},
            "query_params": payload.get("query_params") or {},
            "body": payload.get("body"),
            "auth_type": (payload.get("auth_type") or "none").lower(),
            "has_auth_token": bool(payload.get("auth_token")),
            "expected_status": int(payload.get("expected_status") or 200),
            "expected_json_key": (payload.get("expected_json_key") or "").strip(),
            "expected_text": (payload.get("expected_text") or "").strip(),
            "schedule_interval": interval,
            "scheduled": bool(payload.get("scheduled", True)),
            "last_result": None,
            "history": [],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        # Run immediately (note: we don't persist raw auth_token in plain history summaries)
        run_cfg = dict(test_obj)
        run_cfg["auth_token"] = payload.get("auth_token", "")
        result = self.execute_request(run_cfg)
        test_obj["last_result"] = result
        test_obj["history"].append({
            "checked_at": result["checked_at"],
            "passed": result["passed"],
            "status_code": result["status_code"],
            "latency_ms": result["latency_ms"],
        })
        self._persist_test(test_obj)
        return True, test_obj

    def run_saved_test(self, test_id, org_id=None, override_token=None):
        with self._lock:
            test_obj = self.tests.get(test_id)
            if not test_obj:
                return False, "API test not found"
            if org_id and test_obj.get("org_id") != org_id:
                return False, "Access denied"
            cfg = dict(test_obj)

        if override_token:
            cfg["auth_token"] = override_token
        result = self.execute_request(cfg)
        with self._lock:
            t = dict(self.tests[test_id])
            t["last_result"] = result
            hist = list(t.get("history") or [])
            hist.append({
                "checked_at": result["checked_at"],
                "passed": result["passed"],
                "status_code": result["status_code"],
                "latency_ms": result["latency_ms"],
            })
            t["history"] = hist[-25:]
        self._persist_test(t)
        return True, {"test": t, "result": result}

    def list_tests(self, org_id):
        with self._lock:
            return [dict(t) for t in self.tests.values() if t.get("org_id") == org_id]

    def delete_test(self, test_id, org_id):
        with self._lock:
            t = self.tests.get(test_id)
            if not t:
                return False, "API test not found"
            if t.get("org_id") != org_id:
                return False, "Access denied"
            del self.tests[test_id]
            self._save_json()
        if mongodb_client.is_connected():
            try:
                mongodb_client.db.api_tests.delete_one({"id": test_id, "org_id": org_id})
            except Exception:
                pass
        return True, "API test deleted"

    def run_due_tests(self):
        now = datetime.now(timezone.utc)
        ran = []
        with self._lock:
            items = [dict(t) for t in self.tests.values() if t.get("scheduled", True)]
        for t in items:
            last = (t.get("last_result") or {}).get("checked_at")
            due = True
            if last:
                try:
                    dt = datetime.fromisoformat(last.replace("Z", "+00:00"))
                    due = (now - dt).total_seconds() >= int(t.get("schedule_interval", 300))
                except Exception:
                    due = True
            if due:
                ok, res = self.run_saved_test(t["id"])
                if ok:
                    ran.append(res)
        return ran


api_tester = APITesterEngine()
