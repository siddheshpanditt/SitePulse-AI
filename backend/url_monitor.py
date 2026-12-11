import json
import logging
import os
import socket
import ssl
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests

from mongodb_client import mongodb_client
from security import revalidate_dns_before_connect, validate_safe_url

logger = logging.getLogger(__name__)


class URLMonitor:
    """Monitors target URLs, tracks latency/SSL expiry, and persists to MongoDB or JSON."""

    def __init__(self):
        self._lock = threading.Lock()
        data_dir = os.environ.get("DATA_DIR", "").strip()
        if data_dir:
            os.makedirs(data_dir, exist_ok=True)
            self.urls_file = os.path.join(data_dir, "monitored_urls.json")
        else:
            self.urls_file = "monitored_urls.json"
        self.monitored_urls = self.load_urls()

    def load_urls(self):
        if os.path.exists(self.urls_file):
            try:
                with open(self.urls_file, "r") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
            except Exception as e:
                logger.warning(f"Failed to load {self.urls_file}: {e}")
        return {}

    def save_urls(self):
        try:
            with open(self.urls_file, "w") as f:
                json.dump(self.monitored_urls, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Failed to save URLs: {e}")

    def sync_from_db(self):
        """Sync monitors with MongoDB when connected."""
        if not mongodb_client.is_connected():
            return
        try:
            db_monitors = mongodb_client.get_monitors()
            with self._lock:
                if db_monitors:
                    for item in db_monitors:
                        url = item.get("url")
                        if url:
                            self.monitored_urls[url] = item
                    self.save_urls()
                elif self.monitored_urls:
                    for item in self.monitored_urls.values():
                        mongodb_client.upsert_monitor(item)
        except Exception as e:
            logger.warning(f"Failed to sync monitors with MongoDB: {e}")

    def _normalize_url(self, url):
        url = (url or "").strip()
        if not url:
            return ""
        parsed = urlparse(url)
        if not parsed.scheme:
            url = "https://" + url
        return url

    def _default_name(self, url):
        parsed = urlparse(url)
        return parsed.netloc or url

    def _classify_status(self, status_code, response_time, is_reachable, expected_status=200):
        if not is_reachable or status_code == 0 or status_code >= 500:
            return "down"
        if expected_status and status_code != int(expected_status):
            if 200 <= status_code < 400 and expected_status == 200:
                return "degraded" if response_time > 2000 else "operational"
            return "down" if status_code >= 500 else "degraded"
        if response_time > 2000:
            return "degraded"
        return "operational"

    def check_ssl_expiry(self, url):
        """Check SSL certificate expiration for HTTPS URLs."""
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.hostname:
            return {"valid": False, "days_remaining": None, "expires": None, "issuer": None, "error": "Not HTTPS"}

        hostname = parsed.hostname
        port = parsed.port or 443
        try:
            ctx = ssl.create_default_context()
            with socket.create_connection((hostname, port), timeout=3.5) as sock:
                with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                    cert = ssock.getpeercert()
                    not_after = cert.get("notAfter")
                    issuer_raw = dict(x[0] for x in cert.get("issuer", ()))
                    issuer = issuer_raw.get("organizationName") or issuer_raw.get("commonName") or "Unknown"
                    days_remaining = None
                    if not_after:
                        expires_dt = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
                        days_remaining = (expires_dt - datetime.now(timezone.utc)).days
                    return {
                        "valid": days_remaining is None or days_remaining >= 0,
                        "days_remaining": days_remaining,
                        "expires": not_after,
                        "issuer": issuer,
                        "error": None,
                    }
        except Exception as e:
            return {"valid": False, "days_remaining": None, "expires": None, "issuer": None, "error": str(e)}

    def _persist_monitor(self, monitor_data):
        with self._lock:
            self.monitored_urls[monitor_data["url"]] = monitor_data
            self.save_urls()
        if mongodb_client.is_connected():
            try:
                mongodb_client.upsert_monitor(monitor_data)
            except Exception as e:
                logger.warning(f"Failed to upsert monitor to MongoDB: {e}")

    def add_url(self, url, user_id="default", name=None, check_interval=60, expected_status=200, org_id=None, project_id=None, expected_keyword=None):
        """Add URL to monitoring list with SSRF validation and initial health/SSL check."""
        try:
            ok, safe_or_err, resolved_ips = validate_safe_url(url, resolve_dns=True)
            if not ok:
                return {"success": False, "message": safe_or_err}
            url = safe_or_err

            try:
                interval = max(10, min(86400, int(check_interval or 60)))
            except (TypeError, ValueError):
                interval = 60

            try:
                exp_code = int(expected_status or 200)
            except (TypeError, ValueError):
                exp_code = 200

            friendly_name = (name or "").strip() or self._default_name(url)
            result = self.check_url(url, persist=False, check_ssl=True, expected_status=exp_code, expected_keyword=expected_keyword)

            now_iso = datetime.now(timezone.utc).isoformat()
            check_entry = {
                "timestamp": result["checked_at"],
                "status": result["status"],
                "status_code": result["status_code"],
                "response_time": result["response_time"],
                "is_online": result["is_online"],
            }

            url_data = {
                "url": url,
                "name": friendly_name,
                "user_id": user_id,
                "org_id": org_id,
                "project_id": project_id,
                "check_interval": interval,
                "expected_status": exp_code,
                "expected_keyword": (expected_keyword or "").strip() or None,
                "resolved_ips": resolved_ips,
                "paused": False,
                "maintenance_mode": False,
                "status": result["status"],
                "last_check": result["checked_at"],
                "response_time": result["response_time"],
                "status_code": result["status_code"],
                "is_online": result["is_online"],
                "error": result.get("error"),
                "ssl_info": result.get("ssl_info"),
                "recent_checks": [check_entry],
                "uptime_percentage": 100.0 if result["is_online"] else 0.0,
                "added_at": now_iso,
            }

            self._persist_monitor(url_data)
            if mongodb_client.is_connected():
                try:
                    mongodb_client.insert_check_history(url, check_entry)
                except Exception as e:
                    logger.warning(f"Failed to log initial check history: {e}")

            return {"success": True, "message": f"Monitor {friendly_name} added", "monitor": url_data}
        except Exception as e:
            return {"success": False, "message": f"Failed to add URL: {str(e)}"}

    def update_url(self, old_url, new_url=None, name=None, check_interval=None, expected_status=None, org_id=None, expected_keyword=None, maintenance_mode=None):
        """Edit an existing monitor's name, URL, check interval, or expected status."""
        old_url = self._normalize_url(old_url)
        with self._lock:
            existing = self.monitored_urls.get(old_url)
            if not existing:
                return {"success": False, "message": "Monitor not found"}
            if org_id and existing.get("org_id") and existing.get("org_id") != org_id:
                return {"success": False, "message": "Access denied for this organization"}
            updated = dict(existing)

        if new_url and self._normalize_url(new_url) != old_url:
            ok, safe_or_err, _ = validate_safe_url(new_url, resolve_dns=True)
            if not ok:
                return {"success": False, "message": safe_or_err}
            target_url = safe_or_err
        else:
            target_url = old_url

        if name is not None and name.strip():
            updated["name"] = name.strip()
        if check_interval is not None:
            try:
                updated["check_interval"] = max(10, min(86400, int(check_interval)))
            except (TypeError, ValueError):
                pass
        if expected_status is not None:
            try:
                updated["expected_status"] = int(expected_status)
            except (TypeError, ValueError):
                pass
        if maintenance_mode is not None:
            updated["maintenance_mode"] = bool(maintenance_mode)

        updated["url"] = target_url
        with self._lock:
            if target_url != old_url:
                self.monitored_urls.pop(old_url, None)
            self.monitored_urls[target_url] = updated
            self.save_urls()

        if mongodb_client.is_connected():
            try:
                mongodb_client.rename_or_replace_monitor(old_url, updated)
            except Exception as e:
                logger.warning(f"Failed to update monitor in MongoDB: {e}")

        if target_url != old_url:
            self.check_url(target_url, persist=True, check_ssl=True)
            with self._lock:
                updated = self.monitored_urls.get(target_url, updated)

        return {"success": True, "message": "Monitor updated", "monitor": updated}

    def toggle_pause(self, url, org_id=None):
        """Pause or resume monitoring for a URL."""
        url = self._normalize_url(url)
        with self._lock:
            existing = self.monitored_urls.get(url)
            if not existing:
                return {"success": False, "message": "Monitor not found"}
            if org_id and existing.get("org_id") and existing.get("org_id") != org_id:
                return {"success": False, "message": "Access denied for this organization"}
            updated = dict(existing)
            new_paused = not bool(updated.get("paused", False))
            updated["paused"] = new_paused
            updated["maintenance_mode"] = new_paused
            if new_paused:
                updated["status"] = "paused"
            else:
                updated["status"] = "operational" if updated.get("is_online", True) else "down"
            self.monitored_urls[url] = updated
            self.save_urls()

        if mongodb_client.is_connected():
            try:
                mongodb_client.upsert_monitor(updated)
            except Exception as e:
                logger.warning(f"Failed to persist pause state to MongoDB: {e}")

        if not new_paused:
            self.check_url(url, persist=True, check_ssl=False)
            with self._lock:
                updated = self.monitored_urls.get(url, updated)

        return {
            "success": True,
            "paused": new_paused,
            "monitor": updated,
            "message": f"Monitor {'paused' if new_paused else 'resumed'}",
        }

    def check_url(self, url, persist=True, check_ssl=False, expected_status=None, expected_keyword=None):
        """Check single URL status, latency, and optionally SSL expiry with DNS-rebinding SSRF check."""
        url = self._normalize_url(url)
        previous_status = None
        stored_expected = 200
        stored_keyword = None
        with self._lock:
            if url in self.monitored_urls:
                previous_status = self.monitored_urls[url].get("status")
                stored_expected = self.monitored_urls[url].get("expected_status", 200)
                stored_keyword = self.monitored_urls[url].get("expected_keyword")
        exp_code = int(expected_status or stored_expected or 200)
        keyword = expected_keyword if expected_keyword is not None else stored_keyword

        checked_at = datetime.now(timezone.utc).isoformat()
        try:
            url, resolved_ips = revalidate_dns_before_connect(url)
            start_time = time.time()
            response = requests.get(
                url,
                timeout=10,
                allow_redirects=False,
                headers={"User-Agent": "SitePulse-AI-Monitor/2.0"},
            )
            # Safely follow up to 3 redirects while validating each hop against SSRF
            hops = 0
            while response.is_redirect and hops < 3:
                loc = response.headers.get("Location")
                if not loc:
                    break
                next_url = loc if loc.startswith("http") else f"{urlparse(url).scheme}://{urlparse(url).netloc}{loc}"
                next_url, _ = revalidate_dns_before_connect(next_url)
                response = requests.get(
                    next_url,
                    timeout=10,
                    allow_redirects=False,
                    headers={"User-Agent": "SitePulse-AI-Monitor/2.0"},
                )
                hops += 1

            response_time = round((time.time() - start_time) * 1000, 2)
            status = self._classify_status(response.status_code, response_time, True, expected_status=exp_code)
            err_msg = None
            if keyword and keyword not in (response.text or ""):
                status = "degraded"
                err_msg = f"Expected keyword '{keyword}' missing from response"
            is_online = status != "down"
            result = {
                "url": url,
                "status_code": response.status_code,
                "response_time": response_time,
                "status": status,
                "is_online": is_online,
                "error": err_msg,
                "final_url": response.url,
                "resolved_ips": resolved_ips,
                "checked_at": checked_at,
                "previous_status": previous_status,
            }
        except requests.exceptions.Timeout:
            result = {
                "url": url,
                "status_code": 0,
                "response_time": 10000.0,
                "status": "down",
                "is_online": False,
                "error": "Request timed out",
                "checked_at": checked_at,
                "previous_status": previous_status,
            }
        except Exception as e:
            result = {
                "url": url,
                "status_code": 0,
                "response_time": 0.0,
                "status": "down",
                "is_online": False,
                "error": str(e),
                "checked_at": checked_at,
                "previous_status": previous_status,
            }

        existing_ssl = None
        with self._lock:
            if url in self.monitored_urls:
                existing_ssl = self.monitored_urls[url].get("ssl_info")

        if check_ssl or existing_ssl is None:
            result["ssl_info"] = self.check_ssl_expiry(url)
        else:
            result["ssl_info"] = existing_ssl

        if persist:
            self._record_check_result(url, result)

        return result

    def _record_check_result(self, url, result):
        check_entry = {
            "timestamp": result["checked_at"],
            "status": result["status"],
            "status_code": result["status_code"],
            "response_time": result["response_time"],
            "is_online": result["is_online"],
        }

        updated_monitor = None
        with self._lock:
            if url in self.monitored_urls:
                item = dict(self.monitored_urls[url])
                history = list(item.get("recent_checks") or [])
                history.append(check_entry)
                history = history[-24:]
                online_count = sum(1 for c in history if c.get("is_online"))
                uptime_pct = round((online_count / len(history)) * 100, 2) if history else 100.0

                item.update({
                    "last_check": result["checked_at"],
                    "response_time": result["response_time"],
                    "status_code": result["status_code"],
                    "status": result["status"],
                    "is_online": result["is_online"],
                    "error": result.get("error"),
                    "ssl_info": result.get("ssl_info", item.get("ssl_info")),
                    "recent_checks": history,
                    "uptime_percentage": uptime_pct,
                })
                self.monitored_urls[url] = item
                self.save_urls()
                updated_monitor = item

        if updated_monitor and mongodb_client.is_connected():
            try:
                mongodb_client.upsert_monitor(updated_monitor)
                mongodb_client.insert_check_history(url, check_entry)
            except Exception as e:
                logger.warning(f"Failed to persist check result to MongoDB: {e}")

    def get_monitored_urls(self, user_id="default", org_id=None):
        try:
            with self._lock:
                items = list(self.monitored_urls.values())
            normalized = []
            for item in items:
                if org_id and item.get("org_id") and item.get("org_id") != org_id:
                    continue
                m = dict(item)
                m.setdefault("name", self._default_name(m["url"]))
                m.setdefault("check_interval", 60)
                m.setdefault("expected_status", 200)
                m.setdefault("paused", False)
                m.setdefault("status", "paused" if m.get("paused") else ("operational" if m.get("is_online", True) else "down"))
                m.setdefault("recent_checks", [])
                m.setdefault("uptime_percentage", 100.0 if m.get("is_online", True) else 0.0)
                normalized.append(m)
            return normalized
        except Exception as e:
            logger.error(f"Failed to get monitored URLs: {e}")
            return []

    def remove_url(self, url, user_id="default", org_id=None):
        try:
            url = self._normalize_url(url)
            with self._lock:
                existing = self.monitored_urls.get(url)
                if existing and org_id and existing.get("org_id") and existing.get("org_id") != org_id:
                    return {"success": False, "message": "Access denied for this organization"}
                existed = url in self.monitored_urls
                if existed:
                    del self.monitored_urls[url]
                    self.save_urls()

            if mongodb_client.is_connected():
                try:
                    if mongodb_client.delete_monitor(url):
                        existed = True
                except Exception as e:
                    logger.warning(f"Failed to delete monitor from MongoDB: {e}")

            if existed:
                return {"success": True, "message": "URL removed successfully"}
            return {"success": False, "message": "URL not found"}
        except Exception as e:
            return {"success": False, "message": f"Failed to remove URL: {str(e)}"}

    def check_all_urls(self, user_id="default", refresh_ssl=True):
        urls = self.get_monitored_urls(user_id)
        results = []
        for url_data in urls:
            if url_data.get("paused"):
                continue
            res = self.check_url(url_data["url"], persist=True, check_ssl=refresh_ssl)
            results.append(res)
        return results

    def check_due_monitors(self):
        """Check only active (non-paused) monitors whose check_interval has elapsed."""
        now = datetime.now(timezone.utc)
        results = []
        for url_data in self.get_monitored_urls():
            if url_data.get("paused"):
                continue
            interval = int(url_data.get("check_interval", 60) or 60)
            last_check = url_data.get("last_check")
            due = True
            if last_check:
                try:
                    last_dt = datetime.fromisoformat(last_check.replace("Z", "+00:00"))
                    if last_dt.tzinfo is None:
                        last_dt = last_dt.replace(tzinfo=timezone.utc)
                    due = (now - last_dt).total_seconds() >= interval
                except Exception:
                    due = True
            if due:
                results.append(self.check_url(url_data["url"], persist=True, check_ssl=False))
        return results

    def get_monitor_percentiles(self, url):
        """Compute min/avg/P50/P95/max latency statistics for a monitor."""
        url = self._normalize_url(url)
        samples = []
        if mongodb_client.is_connected():
            try:
                docs = mongodb_client.get_check_history(url=url, limit=100)
                samples = [float(d.get("response_time", 0)) for d in docs if d.get("is_online") and d.get("response_time")]
            except Exception:
                samples = []

        if not samples:
            with self._lock:
                m = self.monitored_urls.get(url) or {}
                samples = [float(c.get("response_time", 0)) for c in (m.get("recent_checks") or []) if c.get("is_online") and c.get("response_time")]

        if not samples:
            return {"count": 0, "min_ms": 0, "avg_ms": 0, "p50_ms": 0, "p95_ms": 0, "p99_ms": 0, "max_ms": 0}

        ordered = sorted(samples)
        n = len(ordered)
        p50 = ordered[int(0.50 * (n - 1))]
        p95 = ordered[int(0.95 * (n - 1))]
        p99 = ordered[int(0.99 * (n - 1))]
        return {
            "count": n,
            "min_ms": round(ordered[0], 1),
            "avg_ms": round(sum(ordered) / n, 1),
            "p50_ms": round(p50, 1),
            "p95_ms": round(p95, 1),
            "p99_ms": round(p99, 1),
            "max_ms": round(ordered[-1], 1),
        }

    def get_summary(self, org_id=None):
        monitors = self.get_monitored_urls(org_id=org_id)
        active_monitors = [m for m in monitors if not m.get("paused")]
        total = len(monitors)
        operational = sum(1 for m in active_monitors if m.get("status") == "operational")
        degraded = sum(1 for m in active_monitors if m.get("status") == "degraded")
        down = sum(1 for m in active_monitors if m.get("status") == "down")
        paused = sum(1 for m in monitors if m.get("paused"))

        latencies = [float(m.get("response_time", 0)) for m in active_monitors if m.get("is_online") and m.get("response_time")]
        avg_latency = round(sum(latencies) / len(latencies), 1) if latencies else 0.0

        uptimes = [float(m.get("uptime_percentage", 100.0)) for m in active_monitors]
        overall_uptime = round(sum(uptimes) / len(uptimes), 2) if uptimes else 100.0

        ssl_expiring_soon = 0
        soonest_ssl_days = None
        for m in monitors:
            ssl_info = m.get("ssl_info") or {}
            days = ssl_info.get("days_remaining")
            if isinstance(days, int):
                if days <= 30:
                    ssl_expiring_soon += 1
                if soonest_ssl_days is None or days < soonest_ssl_days:
                    soonest_ssl_days = days

        return {
            "total": total,
            "operational": operational,
            "degraded": degraded,
            "down": down,
            "paused": paused,
            "avg_response_time": avg_latency,
            "overall_uptime": overall_uptime,
            "ssl_expiring_soon": ssl_expiring_soon,
            "soonest_ssl_days": soonest_ssl_days,
        }


# Global instance
url_monitor = URLMonitor()
