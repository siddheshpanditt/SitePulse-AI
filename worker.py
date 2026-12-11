"""Independent Celery Worker Entrypoint for distributed background monitoring & retries."""

import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(BASE_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from task_queue import celery_app  # noqa: E402

if celery_app is not None:
    from api_tester import api_tester
    from mongodb_client import mongodb_client
    from url_monitor import url_monitor

    mongodb_client.connect()
    url_monitor.sync_from_db()

    @celery_app.task(bind=True, max_retries=3, default_retry_delay=10, name="worker.probe_due_monitors_task")
    def probe_due_monitors_task(self):
        try:
            results = url_monitor.check_due_monitors()
            return {"checked": len(results)}
        except Exception as exc:
            raise self.retry(exc=exc)

    @celery_app.task(bind=True, max_retries=3, default_retry_delay=15, name="worker.run_due_api_tests_task")
    def run_due_api_tests_task(self):
        try:
            results = api_tester.run_due_tests()
            return {"executed": len(results)}
        except Exception as exc:
            raise self.retry(exc=exc)
