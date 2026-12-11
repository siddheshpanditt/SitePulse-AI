"""Gunicorn configuration for SitePulse AI."""

import os

# Patch stdlib (socket, ssl, threading) BEFORE Gunicorn imports app:app / requests / pymongo.
# This prevents gevent+urllib3 SSL RecursionError and threading weakref ReferenceError.
from gevent import monkey

monkey.patch_all()


def post_worker_init(worker):
    """Start background monitoring & DB init inside the worker process."""
    if os.environ.get("DISABLE_BACKGROUND_MONITORING", "").lower() == "true":
        return
    from backend.app import start_background_services

    start_background_services()
