"""Background Task Queue & Cache: Redis + Celery when configured, with cooperative in-process fallback."""

import json
import logging
import os
import threading
import time

logger = logging.getLogger(__name__)

REDIS_URL = os.environ.get("REDIS_URL", "").strip()
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", REDIS_URL).strip()

try:
    import redis
except ImportError:
    redis = None

try:
    from celery import Celery
except ImportError:
    Celery = None


class CacheBackend:
    """TTL cache backed by Redis when available, falling back to thread-safe memory dict."""

    def __init__(self):
        self._lock = threading.Lock()
        self._mem = {}
        self._redis = None
        if REDIS_URL and redis is not None:
            try:
                client = redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=2)
                client.ping()
                self._redis = client
                logger.info("Connected to Redis cache backend")
            except Exception as e:
                logger.warning(f"Redis unavailable, using in-memory cache fallback: {e}")

    def is_redis_connected(self):
        return self._redis is not None

    def get_redis_client(self):
        return self._redis

    def get_json(self, key):
        if self._redis is not None:
            try:
                raw = self._redis.get(key)
                return json.loads(raw) if raw else None
            except Exception:
                pass
        with self._lock:
            item = self._mem.get(key)
            if not item:
                return None
            exp, val = item
            if exp and time.time() > exp:
                del self._mem[key]
                return None
            return val

    def set_json(self, key, value, ttl_seconds=30):
        if self._redis is not None:
            try:
                self._redis.setex(key, ttl_seconds, json.dumps(value, default=str))
                return
            except Exception:
                pass
        with self._lock:
            self._mem[key] = (time.time() + ttl_seconds if ttl_seconds else None, value)


cache_backend = CacheBackend()


def create_celery_app():
    if not CELERY_BROKER_URL or Celery is None:
        return None
    app = Celery("sitepulse_ai", broker=CELERY_BROKER_URL, backend=os.environ.get("CELERY_RESULT_BACKEND", CELERY_BROKER_URL))
    app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        beat_schedule={
            "probe-due-monitors": {
                "task": "worker.probe_due_monitors_task",
                "schedule": 30.0,
            },
            "run-scheduled-api-tests": {
                "task": "worker.run_due_api_tests_task",
                "schedule": 60.0,
            },
        },
    )
    return app


celery_app = create_celery_app()


def get_queue_status():
    return {
        "redis_connected": cache_backend.is_redis_connected(),
        "celery_configured": celery_app is not None,
        "execution_mode": "celery_redis" if (celery_app is not None and cache_backend.is_redis_connected()) else "in_process_gevent",
    }
