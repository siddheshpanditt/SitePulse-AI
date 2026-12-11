"""Authentication, JWT refresh, RBAC, API keys, SaaS plan quotas, and tenant isolation tests."""

from unittest.mock import MagicMock

import requests
import url_monitor as url_monitor_mod


def test_auth_signup_login_and_refresh(client):
    res = client.post("/auth/signup", json={
        "username": "charlie_ops",
        "email": "charlie@sitepulse.test",
        "password": "ValidPassword99!",
    })
    assert res.status_code in (200, 201)

    dup = client.post("/auth/signup", json={
        "username": "charlie_ops",
        "email": "charlie2@sitepulse.test",
        "password": "ValidPassword99!",
    })
    assert dup.status_code == 400

    bad = client.post("/auth/login", json={"username": "charlie_ops", "password": "wrong"})
    assert bad.status_code == 401

    login = client.post("/auth/login", json={"username": "charlie_ops", "password": "ValidPassword99!"})
    assert login.status_code == 200
    body = login.get_json()
    assert body["access_token"]
    assert body["refresh_token"]

    ref = client.post("/auth/refresh", headers={"Authorization": f"Bearer {body['refresh_token']}"})
    assert ref.status_code == 200
    assert ref.get_json()["access_token"]


def test_strict_cross_tenant_isolation(client, alice, bob, monkeypatch):
    import api_tester as api_tester_mod
    monkeypatch.setattr(api_tester_mod, "validate_safe_url", lambda url, resolve_dns=True: (True, url, ["8.8.8.8"]))
    monkeypatch.setattr(api_tester_mod, "revalidate_dns_before_connect", lambda url: (url, ["8.8.8.8"]))
    fr = MagicMock(); fr.status_code = 200; fr.text = '{"ok":true}'; fr.json.return_value = {"ok": True}
    monkeypatch.setattr(requests, "request", lambda *a, **kw: fr)

    # Alice creates a deployment and an API test inside her org
    dep_res = client.post(
        "/api/v2/deployments",
        headers=alice["headers"],
        json={"version": "v1.0.0-alice", "service": "billing-api"},
    )
    assert dep_res.status_code == 200

    test_res = client.post(
        "/api/v2/api-tests",
        headers=alice["headers"],
        json={"name": "Alice Private Endpoint", "url": "https://8.8.8.8/health", "method": "GET"},
    )
    assert test_res.status_code == 200
    alice_test_id = test_res.get_json()["test"]["id"]

    # Bob tries to access Alice's org via X-Organization-Id -> MUST get 403
    forbid = client.get(
        "/api/v2/deployments",
        headers={"Authorization": f"Bearer {bob['token']}", "X-Organization-Id": alice["org_id"]},
    )
    assert forbid.status_code == 403

    # Bob queries his own org -> must NOT see Alice's deployment or API test
    bob_deps = client.get("/api/v2/deployments", headers=bob["headers"]).get_json()["deployments"]
    assert all(d["version"] != "v1.0.0-alice" for d in bob_deps)

    bob_del = client.delete(f"/api/v2/api-tests/{alice_test_id}", headers=bob["headers"])
    assert bob_del.status_code == 404


def test_rbac_and_api_keys_and_quotas(client, alice, bob, monkeypatch):
    monkeypatch.setattr(url_monitor_mod, "validate_safe_url", lambda url, resolve_dns=True: (True, url, ["8.8.8.8"]))
    monkeypatch.setattr(url_monitor_mod, "revalidate_dns_before_connect", lambda url: (url, ["8.8.8.8"]))
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.is_redirect = False
    fake_resp.text = "ok"
    monkeypatch.setattr(requests, "get", lambda *a, **kw: fake_resp)
    # Prevent TLS/socket connect during offline test when add_url invokes check_ssl=True
    monkeypatch.setattr(url_monitor_mod.url_monitor, "check_ssl_expiry", lambda *a, **kw: None)
    # Alice invites Bob as 'viewer' to a shared org she creates
    org_res = client.post(
        "/api/v2/orgs",
        headers=alice["headers"],
        json={"name": "Shared Security Org", "plan": "FREE"},
    )
    assert org_res.status_code == 200
    shared_org = org_res.get_json()["organization"]
    shared_id = shared_org["id"]

    invite_res = client.post(
        "/api/v2/orgs/invite",
        headers={"Authorization": f"Bearer {alice['token']}", "X-Organization-Id": shared_id},
        json={"email": "bob@sitepulse.test", "role": "viewer"},
    )
    assert invite_res.status_code == 200
    token = invite_res.get_json()["invitation"]["token"]

    acc = client.post(
        "/api/v2/orgs/accept-invite",
        headers=bob["headers"],
        json={"token": token},
    )
    assert acc.status_code == 200

    # Bob is 'viewer' in shared_org -> creating an API test requires 'developer' -> 403
    denied = client.post(
        "/api/v2/api-tests",
        headers={"Authorization": f"Bearer {bob['token']}", "X-Organization-Id": shared_id},
        json={"name": "Blocked Viewer Test", "url": "https://8.8.8.8/"},
    )
    assert denied.status_code == 403

    # Test FREE plan monitor quota (5 max)
    for i in range(5):
        r = client.post(
            "/monitor-url",
            headers={"Authorization": f"Bearer {alice['token']}", "X-Organization-Id": shared_id},
            json={"url": f"https://8.8.8.8/q{i}", "name": f"Q{i}"},
        )
        # monitor_url calls check_url which might not have internet; mock not required because add_url only calls check if safe;
        # wait: offline check still persists monitor unless SSRF fails!
        assert r.status_code == 200, r.get_json()

    sixth = client.post(
        "/monitor-url",
        headers={"Authorization": f"Bearer {alice['token']}", "X-Organization-Id": shared_id},
        json={"url": "https://8.8.8.8/q5", "name": "Q5"},
    )
    assert sixth.status_code == 403
    assert "limit" in sixth.get_json()["error"].lower()

    # Create and authenticate using scoped API key
    key_res = client.post(
        "/api/v2/orgs/api-keys",
        headers={"Authorization": f"Bearer {alice['token']}", "X-Organization-Id": shared_id},
        json={"name": "Pytest CI Key", "role": "developer"},
    )
    assert key_res.status_code == 200
    api_key_obj = key_res.get_json()["api_key"]
    raw_key = api_key_obj["raw_key"]
    key_id = api_key_obj["id"]

    via_key = client.get("/api/v2/orgs", headers={"X-API-Key": raw_key})
    assert via_key.status_code == 200
    assert via_key.get_json()["active_org"]["id"] == shared_id

    # Revoke key -> subsequent request fails
    rev = client.delete(
        f"/api/v2/orgs/api-keys/{key_id}",
        headers={"Authorization": f"Bearer {alice['token']}", "X-Organization-Id": shared_id},
    )
    assert rev.status_code == 200
    denied_key = client.get("/api/v2/orgs", headers={"X-API-Key": raw_key})
    assert denied_key.status_code == 401
