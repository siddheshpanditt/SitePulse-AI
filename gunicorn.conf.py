"""Gunicorn configuration for SitePulse AI."""

import os


def post_worker_init(worker):
    """Start background monitoring & DB init after gevent monkey-patching completes."""
    if os.environ.get("DISABLE_BACKGROUND_MONITORING", "").lower() == "true":
        return
    from backend.app import start_background_services

    start_background_services()
