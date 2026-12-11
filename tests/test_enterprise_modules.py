"""Enterprise modules tests: SLA Analytics, Incident Workflows, Distributed, OpenTelemetry, Deployments & Docker."""

from incident_store import incident_store


def test_incident_workflows_postmortem_and_sla_analytics(client, alice):
    inc = incident_store.record_incident(
        title="Checkout 502 Spike",
        message="Upstream gateway timeout on /checkout",
        severity="critical",
        source="https://8.8.8.8/checkout",
        status="open",
        org_id=alice["org_id"],
    )
    inc_id = inc["id"]

    # Deduplication returns same open incident
    dup = incident_store.record_incident(
        title="Checkout 502 Spike",
        message="Upstream gateway timeout repeated",
        severity="critical",
        source="https://8.8.8.8/checkout",
        status="open",
        org_id=alice["org_id"],
    )
    assert dup["id"] == inc_id

    ack = client.post(f"/api/v2/incidents/{inc_id}/ack", headers=alice["headers"])
    assert ack.status_code == 200

    assign = client.post(
        f"/api/v2/incidents/{inc_id}/assign",
        headers=alice["headers"],
        json={"assignee": "alice_sre"},
    )
    assert assign.status_code == 200

    comment = client.post(
        f"/api/v2/incidents/{inc_id}/comments",
        headers=alice["headers"],
        json={"body": "Investigating upstream DB pool exhaustion."},
    )
    assert comment.status_code == 200

    resolve = client.post(f"/incidents/{inc_id}/resolve", headers=alice["headers"])
    assert resolve.status_code == 200

    pm = client.post(f"/api/v2/incidents/{inc_id}/postmortem", headers=alice["headers"])
    assert pm.status_code == 200
    assert "Checkout 502 Spike" in pm.get_json()["postmortem"]["summary"]

    # SLA Analytics
    sla = client.get("/api/v2/sla/analytics?days=30", headers=alice["headers"])
    assert sla.status_code == 200
    sdata = sla.get_json()
    for key in ("uptime_percentage", "error_budget_remaining_minutes", "mttd_minutes", "mttr_minutes"):
        assert key in sdata

    # Notification rules CRUD
    rule = client.post(
        "/api/v2/notification-rules",
        headers=alice["headers"],
        json={"name": "Critical Pager", "channel": "slack", "min_severity": "critical"},
    )
    assert rule.status_code == 200
    rid = rule.get_json()["rule"]["id"]
    rules_list = client.get("/api/v2/notification-rules", headers=alice["headers"]).get_json()["rules"]
    assert any(r["id"] == rid for r in rules_list)
    assert client.delete(f"/api/v2/notification-rules/{rid}", headers=alice["headers"]).status_code == 200


def test_distributed_otel_deployments_and_docker(client, alice):
    # Distributed agent + probe ingestion
    reg = client.post(
        "/api/v2/distributed/agents",
        headers=alice["headers"],
        json={"region": "singapore", "name": "SG Probe 1"},
    )
    assert reg.status_code == 200

    ing = client.post(
        "/api/v2/distributed/ingest",
        headers=alice["headers"],
        json={"region": "india", "url": "https://8.8.8.8", "is_online": True, "latency_ms": 42.5},
    )
    assert ing.status_code == 200

    dist = client.get("/api/v2/distributed/overview", headers=alice["headers"]).get_json()
    assert len(dist["regions"]) == 4

    # OpenTelemetry traces
    tr = client.post("/api/v2/otel/test-trace", headers=alice["headers"])
    assert tr.status_code == 200
    otel = client.get("/api/v2/otel/overview", headers=alice["headers"]).get_json()
    assert otel["total_spans"] >= 1
    assert len(otel["edges"]) >= 1

    # Deployment tracking + regression detection + rollback
    dep = client.post(
        "/api/v2/deployments",
        headers=alice["headers"],
        json={"version": "v2.5.0", "service": "api", "pre_latency_ms": 90, "post_latency_ms": 620, "errors_after": 4},
    )
    assert dep.status_code == 200
    d_obj = dep.get_json()["deployment"]
    assert d_obj["regression_detected"] is True

    rb = client.post(f"/api/v2/deployments/{d_obj['id']}/rollback", headers=alice["headers"])
    assert rb.status_code == 200
    assert rb.get_json()["deployment"]["status"] == "rolled_back"

    # Docker monitoring graceful behavior when daemon is absent/present
    dock = client.get("/api/v2/docker/containers", headers=alice["headers"])
    assert dock.status_code == 200
    assert "available" in dock.get_json()
