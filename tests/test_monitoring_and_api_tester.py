"""Monitoring engine and multi-method API Testing engine tests."""

from unittest.mock import MagicMock

import requests
import api_tester as api_tester_mod
import url_monitor as url_monitor_mod


def test_monitor_crud_ssrf_and_percentiles(client, alice, monkeypatch):
    # SSRF target blocked at API boundary
    bad = client.post(
        "/monitor-url",
        headers=alice["headers"],
        json={"url": "http://127.0.0.1:5000/secret", "name": "SSRF Probe"},
    )
    assert bad.status_code == 400

    # Mock outbound HTTP call & DNS rebind validation so tests run hermetically
    monkeypatch.setattr(url_monitor_mod, "revalidate_dns_before_connect", lambda url: (url, ["8.8.8.8"]))
    monkeypatch.setattr(url_monitor_mod, "validate_safe_url", lambda url, resolve_dns=True: (True, url, ["8.8.8.8"]))
    monkeypatch.setattr(url_monitor_mod.url_monitor, "check_ssl_expiry", lambda *a, **kw: None)

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.is_redirect = False
    fake_resp.text = "ok healthy service"
    monkeypatch.setattr(requests, "get", lambda *a, **kw: fake_resp)

    add_res = client.post(
        "/monitor-url",
        headers=alice["headers"],
        json={"url": "https://8.8.8.8/api/health", "name": "Edge Health", "check_interval": 30},
    )
    assert add_res.status_code == 200, add_res.get_json()

    # Toggle pause & maintenance mode
    upd = client.put(
        "/monitor-url",
        headers=alice["headers"],
        json={"old_url": "https://8.8.8.8/api/health", "name": "Edge Health v2", "maintenance_mode": True},
    )
    assert upd.status_code == 200
    assert upd.get_json()["monitor"]["maintenance_mode"] is True

    # Details / percentiles endpoint
    hist = client.get("/monitor-details?url=https://8.8.8.8/api/health", headers=alice["headers"])
    assert hist.status_code == 200
    hdata = hist.get_json()
    assert "p95_ms" in hdata["percentiles"]
    assert "p99_ms" in hdata["percentiles"]

    # Remove monitor
    rm = client.delete("/remove-url", headers=alice["headers"], json={"url": "https://8.8.8.8/api/health"})
    assert rm.status_code == 200


def test_api_tester_methods_and_json_assertions(client, alice, monkeypatch):
    monkeypatch.setattr(api_tester_mod, "validate_safe_url", lambda url, resolve_dns=True: (True, url, ["8.8.8.8"]))
    monkeypatch.setattr(api_tester_mod, "revalidate_dns_before_connect", lambda url: (url, ["8.8.8.8"]))

    fake_resp = MagicMock()
    fake_resp.status_code = 201
    fake_resp.text = '{"status":"created","data":{"tier":"pro"}}'
    fake_resp.json.return_value = {"status": "created", "data": {"tier": "pro"}}
    monkeypatch.setattr(requests, "request", lambda *a, **kw: fake_resp)

    # Ad-hoc POST test with nested JSON assertion
    adhoc = client.post(
        "/api/v2/api-tests/execute",
        headers=alice["headers"],
        json={
            "method": "POST",
            "url": "https://8.8.8.8/orders",
            "expected_status": 201,
            "body": {"sku": "pro-plan"},
            "expected_json_key": "data.tier",
        },
    )
    assert adhoc.status_code == 200
    res_json = adhoc.get_json()
    assert res_json["passed"] is True
    assert res_json["status_code"] == 201

    # Save & execute saved test
    create = client.post(
        "/api/v2/api-tests",
        headers=alice["headers"],
        json={
            "name": "Orders API Contract",
            "method": "POST",
            "url": "https://8.8.8.8/orders",
            "expected_status": 201,
            "expected_json_key": "data.tier",
        },
    )
    assert create.status_code == 200
    tid = create.get_json()["test"]["id"]

    run_res = client.post(f"/api/v2/api-tests/{tid}/run", headers=alice["headers"])
    assert run_res.status_code == 200
    assert run_res.get_json()["result"]["passed"] is True
