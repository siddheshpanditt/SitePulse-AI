"""Distributed Global Monitoring: multi-region agent registry, authenticated probe ingestion & regional comparison."""

import json
import logging
import os
import socket
import threading
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests

from mongodb_client import mongodb_client
from security import revalidate_dns_before_connect, validate_safe_url

logger = logging.getLogger(__name__)

REGIONS = {
    "india": {"name": "India (Mumbai)", "code": "ap-south-1", "lat": 19.076, "lon": 72.8777},
    "usa": {"name": "USA (Virginia)", "code": "us-east-1", "lat": 38.9072, "lon": -77.0369},
    "europe": {"name": "Europe (Frankfurt)", "code": "eu-central-1", "lat": 50.1109, "lon": 8.6821},
    "singapore": {"name": "Singapore", "code": "ap-southeast-1", "lat": 1.3521, "lon": 103.8198},
}


class DistributedMonitor:
    """Coordinates multi-region monitoring agents and regional latency/availability comparisons."""

    def __init__(self):
        self._lock = threading.Lock()
        data_dir = os.environ.get("DATA_DIR", "").strip()
        if data_dir:
            os.makedirs(data_dir, exist_ok=True)
            self.dist_file = os.path.join(data_dir, "distributed_probes.json")
        else:
            self.dist_file = "distributed_probes.json"
        self.state = self._load_json()

    def _load_json(self):
        if os.path.exists(self.dist_file):
            try:
                with open(self.dist_file, "r") as f:
                    d = json.load(f)
                    if isinstance(d, dict):
                        d.setdefault("agents", {})
                        d.setdefault("probes", [])
                        return d
            except Exception:
                pass
        return {"agents": {}, "probes": []}

    def _save_json(self):
        try:
            with open(self.dist_file, "w") as f:
                json.dump(self.state, f, indent=2, default=str)
        except Exception:
            pass

    def register_agent(self, org_id, region, name=None):
        region_key = (region or "").strip().lower()
        meta = REGIONS.get(region_key, {"name": region or "Custom Region", "code": region_key or "custom", "lat": 0.0, "lon": 0.0})
        agent_id = f"agent_{region_key}_{uuid.uuid4().hex[:8]}"
        agent = {
            "agent_id": agent_id,
            "org_id": org_id,
            "region": region_key or "custom",
            "region_label": meta["name"],
            "code": meta["code"],
            "lat": meta["lat"],
            "lon": meta["lon"],
            "name": (name or f"{meta['name']} Probe").strip(),
            "status": "online",
            "last_seen": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self.state["agents"][agent_id] = agent
            self._save_json()
        if mongodb_client.is_connected():
            try:
                mongodb_client.db.distributed_agents.replace_one({"agent_id": agent_id}, dict(agent), upsert=True)
            except Exception:
                pass
        return agent

    def ingest_probe(self, org_id, payload):
        """Record an authenticated regional probe measurement from a remote monitoring agent."""
        region = (payload.get("region") or "india").strip().lower()
        meta = REGIONS.get(region, {"name": region, "code": region, "lat": 0.0, "lon": 0.0})
        url = (payload.get("url") or "").strip()
        probe = {
            "id": f"probe_{uuid.uuid4().hex[:10]}",
            "org_id": org_id,
            "agent_id": payload.get("agent_id", f"agent_{region}"),
            "region": region,
            "region_label": meta["name"],
            "lat": meta["lat"],
            "lon": meta["lon"],
            "url": url,
            "is_online": bool(payload.get("is_online", True)),
            "status_code": int(payload.get("status_code", 200)),
            "latency_ms": round(float(payload.get("latency_ms", 0.0)), 2),
            "dns_ip": payload.get("dns_ip"),
            "dns_ms": round(float(payload.get("dns_ms", 0.0)), 2),
            "error": payload.get("error"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self.state["probes"].insert(0, probe)
            self.state["probes"] = self.state["probes"][:400]
            self._save_json()
        return probe

    def run_central_probe(self, org_id, url, region="india"):
        """Run a live regional probe from the active control-plane node for a target URL."""
        ok, safe_or_err, _ = validate_safe_url(url, resolve_dns=True)
        if not ok:
            return False, safe_or_err
        url = safe_or_err
        hostname = urlparse(url).hostname
        dns_start = time.time()
        try:
            url, ips = revalidate_dns_before_connect(url)
            dns_ms = round((time.time() - dns_start) * 1000, 2)
            dns_ip = ips[0] if ips else None
        except Exception as e:
            return False, str(e)

        try:
            t0 = time.time()
            resp = requests.get(url, timeout=10, allow_redirects=False, headers={"User-Agent": "SitePulse-Regional-Probe/2.0"})
            latency_ms = round((time.time() - t0) * 1000, 2)
            probe = self.ingest_probe(org_id, {
                "region": region,
                "agent_id": f"control_plane_{region}",
                "url": url,
                "is_online": resp.status_code < 500,
                "status_code": resp.status_code,
                "latency_ms": latency_ms,
                "dns_ip": dns_ip,
                "dns_ms": dns_ms,
            })
            return True, probe
        except Exception as e:
            probe = self.ingest_probe(org_id, {
                "region": region,
                "agent_id": f"control_plane_{region}",
                "url": url,
                "is_online": False,
                "status_code": 0,
                "latency_ms": 0.0,
                "dns_ip": dns_ip,
                "dns_ms": dns_ms,
                "error": str(e),
            })
            return True, probe

    def get_overview(self, org_id):
        with self._lock:
            agents = [a for a in self.state["agents"].values() if not org_id or not a.get("org_id") or a.get("org_id") == org_id]
            probes = [p for p in self.state["probes"] if not org_id or not p.get("org_id") or p.get("org_id") == org_id]

        region_summary = {}
        for key, meta in REGIONS.items():
            r_probes = [p for p in probes if p.get("region") == key]
            r_agents = [a for a in agents if a.get("region") == key]
            latencies = [p["latency_ms"] for p in r_probes if p.get("is_online") and p.get("latency_ms")]
            avail = round((sum(1 for p in r_probes if p.get("is_online")) / len(r_probes)) * 100, 2) if r_probes else None
            region_summary[key] = {
                "region": key,
                "name": meta["name"],
                "code": meta["code"],
                "lat": meta["lat"],
                "lon": meta["lon"],
                "agents_count": len(r_agents),
                "probes_count": len(r_probes),
                "availability_pct": avail,
                "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
                "latest_dns_ip": r_probes[0].get("dns_ip") if r_probes else None,
                "last_probe": r_probes[0].get("timestamp") if r_probes else None,
            }

        return {
            "regions": list(region_summary.values()),
            "agents": agents,
            "recent_probes": probes[:40],
        }


distributed_monitor = DistributedMonitor()
