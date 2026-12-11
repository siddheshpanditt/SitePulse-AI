"""Docker Container Monitoring using official Docker SDK with strict security controls."""

import logging
import os
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

try:
    import docker
    DOCKER_SDK_AVAILABLE = True
except ImportError:
    docker = None
    DOCKER_SDK_AVAILABLE = False


class DockerMonitor:
    """Collects Docker container health, CPU, memory, network, restart, and log telemetry securely."""

    def __init__(self):
        self._client = None
        self._last_error = None

    def _get_client(self):
        if not DOCKER_SDK_AVAILABLE:
            self._last_error = "Docker SDK not installed"
            return None
        if self._client is not None:
            try:
                self._client.ping()
                self._last_error = None
                return self._client
            except Exception:
                self._client = None

        try:
            self._client = docker.from_env(timeout=3)
            self._client.ping()
            self._last_error = None
            return self._client
        except Exception as e:
            self._client = None
            self._last_error = str(e)
            return None

    def _calc_cpu_percent(self, stats):
        try:
            cpu_stats = stats.get("cpu_stats", {})
            precpu_stats = stats.get("precpu_stats", {})
            cpu_delta = cpu_stats.get("cpu_usage", {}).get("total_usage", 0) - precpu_stats.get("cpu_usage", {}).get("total_usage", 0)
            system_delta = cpu_stats.get("system_cpu_usage", 0) - precpu_stats.get("system_cpu_usage", 0)
            online_cpus = cpu_stats.get("online_cpus") or len(cpu_stats.get("cpu_usage", {}).get("percpu_usage") or []) or 1
            if system_delta > 0 and cpu_delta > 0:
                return round((cpu_delta / system_delta) * online_cpus * 100.0, 2)
        except Exception:
            pass
        return 0.0

    def get_snapshot(self):
        """Return safe container inventory and resource metrics (never exposes raw socket)."""
        client = self._get_client()
        if client is None:
            return {
                "available": False,
                "reason": self._last_error or "Docker daemon is not running or socket not mounted on this host",
                "containers": [],
                "summary": {"total": 0, "running": 0, "unhealthy": 0, "crashed": 0},
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }

        containers_out = []
        running = 0
        unhealthy = 0
        crashed = 0

        try:
            for c in client.containers.list(all=True):
                attrs = c.attrs or {}
                state = attrs.get("State", {})
                status = (c.status or "unknown").lower()
                exit_code = state.get("ExitCode", 0)
                oom_killed = bool(state.get("OOMKilled", False))
                restart_count = int(attrs.get("RestartCount", 0))
                health_status = (state.get("Health") or {}).get("Status", "none")

                cpu_pct = 0.0
                mem_used_mb = 0.0
                mem_limit_mb = 0.0
                mem_pct = 0.0
                net_rx_kb = 0.0
                net_tx_kb = 0.0

                if status == "running":
                    running += 1
                    try:
                        stats = c.stats(stream=False)
                        cpu_pct = self._calc_cpu_percent(stats)
                        mem_stats = stats.get("memory_stats", {})
                        usage = float(mem_stats.get("usage", 0))
                        limit = float(mem_stats.get("limit", 1)) or 1.0
                        mem_used_mb = round(usage / (1024 * 1024), 2)
                        mem_limit_mb = round(limit / (1024 * 1024), 2)
                        mem_pct = round((usage / limit) * 100.0, 2)
                        nets = stats.get("networks") or {}
                        rx = sum(float(n.get("rx_bytes", 0)) for n in nets.values())
                        tx = sum(float(n.get("tx_bytes", 0)) for n in nets.values())
                        net_rx_kb = round(rx / 1024.0, 1)
                        net_tx_kb = round(tx / 1024.0, 1)
                    except Exception:
                        pass

                is_crashed = oom_killed or (status == "exited" and exit_code != 0)
                if is_crashed:
                    crashed += 1
                if health_status == "unhealthy" or is_crashed:
                    unhealthy += 1

                containers_out.append({
                    "id": c.short_id,
                    "name": c.name,
                    "image": (c.image.tags[0] if c.image and c.image.tags else "unknown"),
                    "status": status,
                    "health": health_status,
                    "restart_count": restart_count,
                    "exit_code": exit_code,
                    "oom_killed": oom_killed,
                    "crashed": is_crashed,
                    "started_at": state.get("StartedAt"),
                    "cpu_percent": cpu_pct,
                    "memory_used_mb": mem_used_mb,
                    "memory_limit_mb": mem_limit_mb,
                    "memory_percent": mem_pct,
                    "network_rx_kb": net_rx_kb,
                    "network_tx_kb": net_tx_kb,
                })

            return {
                "available": True,
                "reason": None,
                "containers": containers_out,
                "summary": {
                    "total": len(containers_out),
                    "running": running,
                    "unhealthy": unhealthy,
                    "crashed": crashed,
                },
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception as e:
            logger.error(f"Docker monitoring error: {e}")
            return {
                "available": False,
                "reason": str(e),
                "containers": [],
                "summary": {"total": 0, "running": 0, "unhealthy": 0, "crashed": 0},
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }

    def get_container_logs(self, container_id_or_name, tail=80):
        """Fetch recent stdout/stderr lines for a single container safely."""
        client = self._get_client()
        if client is None:
            return False, "Docker daemon unavailable"
        try:
            container = client.containers.get(container_id_or_name)
            raw = container.logs(tail=min(200, int(tail or 80))).decode("utf-8", errors="replace")
            return True, raw.splitlines()
        except Exception as e:
            return False, str(e)

    def restart_container(self, container_id_or_name):
        """Restart an unhealthy container (must be gated by RBAC + allowlist/approval in caller)."""
        if os.environ.get("ALLOW_DOCKER_CONTROL", "false").lower() != "true":
            return False, "Container restart control is disabled (set ALLOW_DOCKER_CONTROL=true to permit allowlisted restarts)"
        client = self._get_client()
        if client is None:
            return False, "Docker daemon unavailable"
        try:
            container = client.containers.get(container_id_or_name)
            container.restart(timeout=10)
            return True, f"Container {container.name} restarted successfully"
        except Exception as e:
            return False, str(e)


docker_monitor = DockerMonitor()
