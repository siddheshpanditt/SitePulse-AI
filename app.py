import os
import sys
import requests

# Ensure backend directory is on sys.path so backend modules resolve cleanly
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(BASE_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from backend.app import app, metrics_data, run_server, socketio  # noqa: E402


def check_availability(url):
    """Check whether a target URL responds with HTTP 200."""
    try:
        response = requests.get(url, timeout=10)
        return response.status_code == 200
    except requests.RequestException:
        return False


def validate_resources():
    """Validate current system CPU, memory, and balance levels."""
    balance = metrics_data.get("current_balance", 100)
    cpu_usage = metrics_data.get("cpu_usage", 0)
    memory_usage = metrics_data.get("memory_usage", 0)

    if balance < 10:
        return False, "Deposit level is low."
    if cpu_usage > 90 or memory_usage > 90:
        return False, "Resource usage is high."
    return True, "Resources are within acceptable limits."


if __name__ == "__main__":
    run_server()
