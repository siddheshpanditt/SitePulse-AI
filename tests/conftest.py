"""Shared pytest fixtures for isolated SitePulse AI 2.0 testing."""

import os
import shutil
import sys
import tempfile

# Isolate environment before importing application singletons
TEST_DATA_DIR = tempfile.mkdtemp(prefix="sitepulse_pytest_")
os.environ["DATA_DIR"] = TEST_DATA_DIR
os.environ["MONGODB_URI"] = ""
os.environ["DISABLE_BACKGROUND_MONITORING"] = "true"
os.environ["DISABLE_GEVENT_PATCH"] = "true"
os.environ["JWT_SECRET_KEY"] = "pytest-jwt-secret-key-32-chars-minimum"
os.environ["SECRET_KEY"] = "pytest-flask-secret-key-32-chars"

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
for p in (ROOT_DIR, BACKEND_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import pytest  # noqa: E402
from app import app, socketio  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_data_dir():
    yield
    shutil.rmtree(TEST_DATA_DIR, ignore_errors=True)


@pytest.fixture(scope="session")
def client():
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def create_user_and_login(client, username, email, password="StrongPassword123!"):
    signup_res = client.post(
        "/auth/signup",
        json={"username": username, "email": email, "password": password},
    )
    assert signup_res.status_code in (200, 201), signup_res.get_json()
    login_res = client.post(
        "/auth/login",
        json={"username": username, "password": password},
    )
    assert login_res.status_code == 200, login_res.get_json()
    data = login_res.get_json()
    org = data.get("active_org") or data.get("organization")
    return {
        "username": username,
        "token": data["access_token"],
        "refresh_token": data["refresh_token"],
        "org_id": org["id"],
        "org_slug": org["slug"],
        "headers": {
            "Authorization": f"Bearer {data['access_token']}",
            "X-Organization-Id": org["id"],
        },
    }


@pytest.fixture(scope="session")
def alice(client):
    return create_user_and_login(client, "alice_sre", "alice@sitepulse.test")


@pytest.fixture(scope="session")
def bob(client):
    return create_user_and_login(client, "bob_devops", "bob@sitepulse.test")
