"""HTML pages, public status pages, architecture status, and WebSocket tests."""

from app import app, socketio


def test_frontend_routes_and_public_status_page(client, alice):
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/dashboard").status_code == 200
    assert client.get("/status-page").status_code == 200
    assert client.get(f"/status/{alice['org_slug']}").status_code == 200

    pub = client.get(f"/api/public-status?org={alice['org_slug']}")
    assert pub.status_code == 200
    pdata = pub.get_json()
    assert "overall_status" in pdata
    assert pdata["org_slug"] == alice["org_slug"]

    arch = client.get("/api/v2/system/architecture-status", headers=alice["headers"])
    assert arch.status_code == 200
    adata = arch.get_json()
    assert "storage" in adata
    assert "queue" in adata


def test_websocket_connection_and_telemetry_ping():
    ws_client = socketio.test_client(app)
    assert ws_client.is_connected() is True
    received = ws_client.get_received()
    assert any(pkt["name"] in ("connected", "metrics_update") for pkt in received)

    ws_client.emit("request_status")
    status_pkts = ws_client.get_received()
    assert any(pkt["name"] == "status_update" for pkt in status_pkts)
    ws_client.disconnect()
