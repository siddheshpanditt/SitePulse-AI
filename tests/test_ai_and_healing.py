"""AI engines (Isolation Forest, calibrated predictor, Log Intelligence, Copilot) & Self-Healing safety tests."""

from ai_predictor import AIPredictor
from anomaly_detector import AnomalyDetector
from enhanced_self_healing import enhanced_self_healing
from log_intelligence import log_intelligence


def test_isolation_forest_insufficient_then_detects_spike():
    detector = AnomalyDetector(min_samples=20)
    for i in range(19):
        res = detector.ingest_and_evaluate(
            cpu=20.0 + (i % 3),
            memory=40.0 + (i % 2),
            disk=50.0,
            network_speed=100.0,
            latency=120.0 + (i % 5),
            failure_rate=0.0,
        )
        assert res["status"] == "insufficient_data"

    # Normal baseline point activates model
    baseline = detector.ingest_and_evaluate(
        cpu=21.0, memory=40.5, disk=50.0, network_speed=102.0, latency=122.0, failure_rate=0.0
    )
    assert baseline["status"] == "active"
    assert baseline["model"] == "IsolationForest"

    # Extreme spike across multiple features -> anomaly flagged
    spike = detector.ingest_and_evaluate(
        cpu=99.5, memory=98.2, disk=96.0, network_speed=9500.0, latency=8500.0, failure_rate=0.9
    )
    assert spike["status"] == "active"
    assert spike["is_anomaly"] is True
    assert spike["anomaly_score"] >= 50.0
    assert spike["severity"] in ("medium", "high", "critical")
    assert len(spike["affected_metrics"]) >= 1


def test_ai_predictor_separates_statistical_score_from_calibrated_probability():
    pred = AIPredictor()
    early = pred.predict_failure_probability()
    assert early["status"] == "insufficient_data"

    for i in range(15):
        pred.add_metrics(cpu=70 + i * 1.5, memory=75 + i * 1.2, latency=400 + i * 200, is_online=(i < 10))

    res = pred.predict_failure_probability()
    assert "statistical_risk_score" in res
    assert "probability" in res
    assert "failure_probability_pct" in res
    assert res["statistical_risk_score"] > 0
    assert 0.0 <= res["probability"] <= 1.0
    assert len(res["factors"]) >= 1


def test_log_intelligence_and_copilot(client, alice):
    # Ingest two duplicate DB error logs containing a secret URI
    for _ in range(2):
        r = client.post(
            "/api/v2/logs",
            headers=alice["headers"],
            json={
                "service": "payment-worker",
                "source": "database",
                "message": "Database connection timeout on mongodb+srv://user:pass123@db.example.com/prod after 5000ms",
            },
        )
        assert r.status_code == 200
        log_entry = r.get_json()["log"]
        assert "pass123" not in log_entry["message"]
        assert log_entry["severity"] in ("ERROR", "CRITICAL")

    groups = client.get("/api/v2/logs/groups", headers=alice["headers"]).get_json()["groups"]
    assert len(groups) >= 1
    assert groups[0]["count"] >= 2

    exp = client.post(
        f"/api/v2/logs/groups/{groups[0]['group_id']}/explain",
        headers=alice["headers"],
    )
    assert exp.status_code == 200
    assert exp.get_json()["explanation"]

    chat = client.post(
        "/api/v2/copilot/chat",
        headers=alice["headers"],
        json={"question": "Analyse my infrastructure health and recent errors"},
    )
    assert chat.status_code == 200
    body = chat.get_json()
    assert body["answer"]
    assert "get_monitors" in body["tools_called"]


def test_self_healing_allowlist_approval_and_kill_switch(client, alice):
    # Ensure clean kill switch state
    client.post("/api/v2/healing/kill-switch", headers=alice["headers"], json={"enabled": False})

    # Unallowlisted arbitrary action MUST be blocked
    bad = client.post(
        "/api/v2/healing/trigger",
        headers=alice["headers"],
        json={"issue_type": "memory_pressure", "action_name": "rm_rf_everything"},
    )
    assert bad.status_code == 400
    assert "unallowlisted" in bad.get_json()["message"].lower()

    # Destructive action enters human approval gate ('pending_approval')
    pend = client.post(
        "/api/v2/healing/trigger",
        headers=alice["headers"],
        json={"issue_type": "worker_unresponsive", "action_name": "restart_application_worker"},
    )
    assert pend.status_code == 200
    ov = client.get("/api/v2/healing/overview", headers=alice["headers"]).get_json()
    pending = [w for w in ov["recent_healings"] if w["status"] == "pending_approval"]
    assert len(pending) >= 1
    wf_id = pending[0]["id"]

    # Human approval executes allowlisted workflow
    app_res = client.post(f"/api/v2/healing/workflows/{wf_id}/approve", headers=alice["headers"])
    assert app_res.status_code == 200

    # Kill switch halts new recovery triggers
    ks = client.post("/api/v2/healing/kill-switch", headers=alice["headers"], json={"enabled": True})
    assert ks.status_code == 200
    assert ks.get_json()["kill_switch"] is True

    blocked = client.post(
        "/api/v2/healing/trigger",
        headers=alice["headers"],
        json={"issue_type": "memory_pressure", "action_name": "clear_safe_caches"},
    )
    assert blocked.status_code == 400
    assert "kill switch" in blocked.get_json()["message"].lower()

    # Restore kill switch off
    client.post("/api/v2/healing/kill-switch", headers=alice["headers"], json={"enabled": False})
