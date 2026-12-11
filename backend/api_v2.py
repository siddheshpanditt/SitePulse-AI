"""SitePulse AI 2.0 Modular API Blueprint (/api/v2/*) with strict tenant isolation & RBAC."""

import logging
import os
from functools import wraps

from flask import Blueprint, g, jsonify, request
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from ai_copilot import ai_copilot
from ai_predictor import ai_predictor
from anomaly_detector import anomaly_detector
from api_tester import api_tester
from deployment_tracker import deployment_tracker
from distributed_monitor import distributed_monitor
from docker_monitor import docker_monitor
from enhanced_self_healing import enhanced_self_healing
from incident_store import incident_store
from log_intelligence import log_intelligence
from mongodb_client import mongodb_client
from security import rate_limiter
from sla_analytics import compute_sla_analytics
from task_queue import get_queue_status
from telemetry_otel import otel_service
from tenant_manager import SAAS_PLANS, tenant_manager
from url_monitor import url_monitor

logger = logging.getLogger(__name__)

api_v2 = Blueprint("api_v2", __name__, url_prefix="/api/v2")

# Shared runtime metrics reference injected by backend/app.py
_metrics_ref = {}
_socketio_ref = None


def bind_runtime(metrics_data, socketio):
    global _metrics_ref, _socketio_ref
    _metrics_ref = metrics_data
    _socketio_ref = socketio


def resolve_tenant_context(min_role="viewer"):
    """Authenticate via JWT or X-API-Key and enforce strict organization membership & RBAC."""
    username = None
    api_key_record = None

    raw_api_key = request.headers.get("X-API-Key", "").strip()
    if raw_api_key:
        api_key_record = tenant_manager.verify_api_key(raw_api_key)
        if not api_key_record:
            return None, None, None, (jsonify({"error": "Invalid or revoked API key"}), 401)
        username = api_key_record.get("created_by") or "api-key"
    else:
        try:
            verify_jwt_in_request()
            username = get_jwt_identity()
        except Exception:
            return None, None, None, (jsonify({"error": "Authentication required"}), 401)

    requested_org_id = (
        request.headers.get("X-Organization-Id")
        or request.args.get("org_id")
        or (api_key_record.get("org_id") if api_key_record else None)
    )

    if requested_org_id:
        org = tenant_manager.get_organization(requested_org_id)
        if not org:
            return None, None, None, (jsonify({"error": "Organization not found"}), 404)
        if api_key_record:
            role = "developer" if "write" in api_key_record.get("scopes", []) else "viewer"
        else:
            role = tenant_manager.get_user_role(requested_org_id, username)
        if not role:
            return None, None, None, (jsonify({"error": "Forbidden: cross-tenant access denied"}), 403)
    else:
        org = tenant_manager.ensure_user_org(username)
        role = tenant_manager.get_user_role(org["id"], username) or "owner"

    from tenant_manager import ROLE_HIERARCHY

    if ROLE_HIERARCHY.get(role, 0) < ROLE_HIERARCHY.get(min_role, 99):
        return None, None, None, (jsonify({"error": f"Insufficient permissions: '{min_role}' role required"}), 403)

    return username, org, role, None


def tenant_auth(min_role="viewer"):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            username, org, role, err = resolve_tenant_context(min_role=min_role)
            if err:
                return err
            g.current_user = username
            g.current_org = org
            g.current_role = role
            return fn(*args, **kwargs)
        return wrapper
    return decorator


# ----------------------------------------------------------------------
# Organizations, Workspaces, RBAC, API Keys & Billing Plans
# ----------------------------------------------------------------------
@api_v2.route("/orgs", methods=["GET"])
@tenant_auth("viewer")
def list_orgs():
    orgs = tenant_manager.get_user_organizations(g.current_user)
    plan_key, plan_cfg = tenant_manager.get_plan_details(g.current_org["id"])
    org_id = g.current_org["id"]
    usage = {
        "monitors": len(url_monitor.get_monitored_urls(org_id=org_id)),
        "api_tests": len(api_tester.list_tests(org_id)),
        "members": len(g.current_org.get("members", [])),
        "projects": len(g.current_org.get("projects", [])),
    }
    return jsonify({
        "active_org": g.current_org,
        "role": g.current_role,
        "organizations": orgs,
        "plan_key": plan_key,
        "plan": plan_cfg,
        "plans_catalog": SAAS_PLANS,
        "usage": usage,
        "invitations": tenant_manager.get_invitations(org_id),
    })


@api_v2.route("/orgs", methods=["POST"])
@tenant_auth("viewer")
def create_org():
    data = request.get_json() or {}
    ok, res = tenant_manager.create_organization(g.current_user, data.get("name"), plan=data.get("plan", "FREE"))
    if not ok:
        return jsonify({"error": res}), 400
    return jsonify({"success": True, "organization": res})


@api_v2.route("/orgs/projects", methods=["POST"])
@tenant_auth("developer")
def add_project():
    data = request.get_json() or {}
    ok, res = tenant_manager.add_project(g.current_org["id"], g.current_user, data.get("name"), data.get("environment", "production"))
    if not ok:
        return jsonify({"error": res}), 400
    return jsonify({"success": True, "project": res})


@api_v2.route("/orgs/invite", methods=["POST"])
@tenant_auth("admin")
def invite_member():
    data = request.get_json() or {}
    email = (data.get("email") or "").strip()
    if not email or "@" not in email:
        return jsonify({"error": "Valid email is required"}), 400
    ok, res = tenant_manager.invite_member(g.current_org["id"], g.current_user, email, data.get("role", "developer"))
    if not ok:
        return jsonify({"error": res}), 400
    return jsonify({"success": True, "invitation": res})


@api_v2.route("/orgs/accept-invite", methods=["POST"])
@tenant_auth("viewer")
def accept_invite():
    data = request.get_json() or {}
    ok, res = tenant_manager.accept_invitation((data.get("token") or "").strip(), g.current_user)
    if not ok:
        return jsonify({"error": res}), 400
    return jsonify({"success": True, "organization": res})


@api_v2.route("/orgs/members/<target_username>/role", methods=["PUT"])
@tenant_auth("admin")
def update_role(target_username):
    data = request.get_json() or {}
    ok, res = tenant_manager.update_member_role(g.current_org["id"], g.current_user, target_username, data.get("role"))
    if not ok:
        return jsonify({"error": res}), 400
    return jsonify({"success": True, "member": res})


@api_v2.route("/orgs/api-keys", methods=["GET"])
@tenant_auth("developer")
def list_api_keys():
    return jsonify({"api_keys": tenant_manager.list_api_keys(g.current_org["id"])})


@api_v2.route("/orgs/api-keys", methods=["POST"])
@tenant_auth("admin")
def create_api_key():
    data = request.get_json() or {}
    key_obj = tenant_manager.create_api_key(g.current_org["id"], g.current_user, data.get("name"), data.get("scopes"))
    return jsonify({"success": True, "api_key": key_obj})


@api_v2.route("/orgs/api-keys/<key_id>", methods=["DELETE"])
@tenant_auth("admin")
def revoke_api_key(key_id):
    ok = tenant_manager.revoke_api_key(g.current_org["id"], g.current_user, key_id)
    if not ok:
        return jsonify({"error": "API key not found"}), 404
    return jsonify({"success": True})


@api_v2.route("/orgs/plan", methods=["POST"])
@tenant_auth("admin")
def update_plan():
    data = request.get_json() or {}
    ok, res = tenant_manager.update_plan(g.current_org["id"], g.current_user, data.get("plan"), sla_target=data.get("sla_target"))
    if not ok:
        return jsonify({"error": res}), 400
    return jsonify({"success": True, "organization": res})


@api_v2.route("/orgs/audit-logs", methods=["GET"])
@tenant_auth("viewer")
def get_org_audit():
    return jsonify({"audit_logs": tenant_manager.get_audit_logs(g.current_org["id"], limit=100)})


# ----------------------------------------------------------------------
# API Testing Engine
# ----------------------------------------------------------------------
@api_v2.route("/api-tests", methods=["GET"])
@tenant_auth("viewer")
def list_api_tests():
    return jsonify({"tests": api_tester.list_tests(g.current_org["id"])})


@api_v2.route("/api-tests", methods=["POST"])
@tenant_auth("developer")
def create_api_test():
    org_id = g.current_org["id"]
    existing = api_tester.list_tests(org_id)
    allowed, err_msg = tenant_manager.check_quota(org_id, "api_tests", len(existing))
    if not allowed:
        return jsonify({"error": err_msg}), 403

    data = request.get_json() or {}
    ok, res = api_tester.create_test(org_id, g.current_user, data)
    if not ok:
        return jsonify({"error": res}), 400
    tenant_manager.record_audit(org_id, g.current_user, "api_test.created", res["id"], {"url": res["url"], "method": res["method"]})
    return jsonify({"success": True, "test": res})


@api_v2.route("/api-tests/execute", methods=["POST"])
@tenant_auth("developer")
def execute_adhoc_api_test():
    ok_rate, _ = rate_limiter.allow(f"apitest:{g.current_user}", max_requests=30, window_seconds=60)
    if not ok_rate:
        return jsonify({"error": "Rate limit exceeded"}), 429
    data = request.get_json() or {}
    result = api_tester.execute_request(data)
    return jsonify(result), (200 if result.get("success") or result.get("error") else 400)


@api_v2.route("/api-tests/<test_id>/run", methods=["POST"])
@tenant_auth("developer")
def run_saved_api_test(test_id):
    data = request.get_json(silent=True) or {}
    ok, res = api_tester.run_saved_test(test_id, org_id=g.current_org["id"], override_token=data.get("auth_token"))
    if not ok:
        return jsonify({"error": res}), 404
    return jsonify({"success": True, **res})


@api_v2.route("/api-tests/<test_id>", methods=["DELETE"])
@tenant_auth("developer")
def delete_api_test(test_id):
    ok, msg = api_tester.delete_test(test_id, g.current_org["id"])
    if not ok:
        return jsonify({"error": msg}), 404
    return jsonify({"success": True, "message": msg})


# ----------------------------------------------------------------------
# Docker Monitoring
# ----------------------------------------------------------------------
@api_v2.route("/docker/containers", methods=["GET"])
@tenant_auth("viewer")
def list_docker_containers():
    return jsonify(docker_monitor.get_snapshot())


@api_v2.route("/docker/containers/<container_id>/logs", methods=["GET"])
@tenant_auth("developer")
def get_docker_logs(container_id):
    tail = request.args.get("tail", 80)
    ok, res = docker_monitor.get_container_logs(container_id, tail=tail)
    if not ok:
        return jsonify({"error": res}), 400
    return jsonify({"container": container_id, "lines": res})


@api_v2.route("/docker/containers/<container_id>/restart", methods=["POST"])
@tenant_auth("admin")
def restart_docker_container(container_id):
    ok, msg = enhanced_self_healing.propose_or_execute(
        "container_unhealthy",
        context={"container": container_id, "action_name": "restart_unhealthy_container"},
        org_id=g.current_org["id"],
        actor=g.current_user,
    )
    tenant_manager.record_audit(g.current_org["id"], g.current_user, "docker.restart_requested", container_id, {"message": msg})
    return jsonify({"success": ok, "message": msg}), (200 if ok else 400)


# ----------------------------------------------------------------------
# AI Anomaly Detection, Log Intelligence & Copilot
# ----------------------------------------------------------------------
@api_v2.route("/ai/anomalies", methods=["GET"])
@tenant_auth("viewer")
def get_ai_anomalies():
    return jsonify(anomaly_detector.get_summary(org_id=g.current_org["id"]))


@api_v2.route("/logs", methods=["GET"])
@tenant_auth("viewer")
def query_logs():
    search = request.args.get("search", "")
    severity = request.args.get("severity", "ALL")
    service = request.args.get("service", "all")
    source = request.args.get("source", "all")
    hours = int(request.args.get("hours", 24))
    logs = log_intelligence.query(org_id=g.current_org["id"], search=search, severity=severity, service=service, source=source, hours=hours)
    return jsonify({"logs": logs, "count": len(logs)})


@api_v2.route("/logs", methods=["POST"])
@tenant_auth("developer")
def ingest_log():
    data = request.get_json() or {}
    if not data.get("message"):
        return jsonify({"error": "Log message is required"}), 400
    entry = log_intelligence.ingest(
        message=data.get("message"),
        service=data.get("service", "application"),
        source=data.get("source", "application"),
        severity=data.get("severity"),
        stack_trace=data.get("stack_trace"),
        org_id=g.current_org["id"],
    )
    return jsonify({"success": True, "log": entry})


@api_v2.route("/logs/groups", methods=["GET"])
@tenant_auth("viewer")
def get_log_groups():
    hours = int(request.args.get("hours", 24))
    return jsonify({
        "groups": log_intelligence.get_error_groups(org_id=g.current_org["id"], hours=hours),
        "frequency": log_intelligence.get_error_frequency(org_id=g.current_org["id"], hours=hours),
    })


@api_v2.route("/logs/groups/<group_id>/explain", methods=["POST"])
@tenant_auth("viewer")
def explain_log_group(group_id):
    return jsonify(log_intelligence.explain_log_group(group_id, org_id=g.current_org["id"]))


@api_v2.route("/copilot/chat", methods=["POST"])
@tenant_auth("viewer")
def copilot_chat():
    ok_rate, _ = rate_limiter.allow(f"copilot:{g.current_user}", max_requests=25, window_seconds=60)
    if not ok_rate:
        return jsonify({"error": "Copilot rate limit exceeded"}), 429

    data = request.get_json() or {}
    question = data.get("question", "")

    def _get_sla(org_id):
        org = tenant_manager.get_organization(org_id) or {}
        return compute_sla_analytics(
            url_monitor.get_monitored_urls(org_id=org_id),
            incident_store.get_incidents(org_id=org_id),
            sla_target=org.get("sla_target", 99.9),
        )

    providers = {
        "get_monitors": lambda oid: url_monitor.get_monitored_urls(org_id=oid),
        "get_incidents": lambda oid: incident_store.get_incidents(org_id=oid),
        "get_metrics": lambda: _metrics_ref,
        "get_prediction": lambda: ai_predictor.predict_failure_probability(),
        "get_anomaly": lambda oid: anomaly_detector.get_summary(org_id=oid),
        "get_log_groups": lambda oid: log_intelligence.get_error_groups(org_id=oid),
        "get_sla": _get_sla,
        "get_deployments": lambda oid: deployment_tracker.list_deployments(oid),
    }
    res = ai_copilot.chat(question, g.current_org["id"], g.current_user, providers)
    if "error" in res:
        return jsonify(res), 400
    return jsonify(res)


# ----------------------------------------------------------------------
# Autonomous Self-Healing Control Plane
# ----------------------------------------------------------------------
@api_v2.route("/healing/overview", methods=["GET"])
@tenant_auth("viewer")
def healing_overview():
    return jsonify(enhanced_self_healing.get_healing_stats(org_id=g.current_org["id"]))


@api_v2.route("/healing/trigger", methods=["POST"])
@tenant_auth("developer")
def healing_trigger():
    data = request.get_json() or {}
    issue_type = data.get("issue_type", "memory_pressure")
    action_name = data.get("action_name")
    ctx = dict(data.get("context") or {})
    if action_name:
        ctx["action_name"] = action_name
    ok, msg = enhanced_self_healing.propose_or_execute(
        issue_type,
        context=ctx,
        org_id=g.current_org["id"],
        actor=g.current_user,
        force_approval=bool(data.get("require_approval", False)),
    )
    tenant_manager.record_audit(g.current_org["id"], g.current_user, "healing.triggered", issue_type, {"message": msg})
    return jsonify({"success": ok, "message": msg}), (200 if ok else 400)


@api_v2.route("/healing/workflows/<wf_id>/approve", methods=["POST"])
@tenant_auth("admin")
def healing_approve(wf_id):
    ok, msg = enhanced_self_healing.approve_workflow(wf_id, g.current_user, org_id=g.current_org["id"])
    tenant_manager.record_audit(g.current_org["id"], g.current_user, "healing.approved", wf_id, {"message": msg})
    return jsonify({"success": ok, "message": msg}), (200 if ok else 400)


@api_v2.route("/healing/workflows/<wf_id>/reject", methods=["POST"])
@tenant_auth("admin")
def healing_reject(wf_id):
    ok, msg = enhanced_self_healing.reject_workflow(wf_id, g.current_user, org_id=g.current_org["id"])
    return jsonify({"success": ok, "message": msg}), (200 if ok else 400)


@api_v2.route("/healing/kill-switch", methods=["POST"])
@tenant_auth("admin")
def healing_kill_switch():
    data = request.get_json() or {}
    enabled = bool(data.get("enabled", True))
    state = enhanced_self_healing.set_kill_switch(enabled, actor=g.current_user)
    tenant_manager.record_audit(g.current_org["id"], g.current_user, "healing.kill_switch", str(state), {})
    return jsonify({"success": True, "kill_switch": state})


# ----------------------------------------------------------------------
# Distributed Global Monitoring
# ----------------------------------------------------------------------
@api_v2.route("/distributed/overview", methods=["GET"])
@tenant_auth("viewer")
def distributed_overview():
    return jsonify(distributed_monitor.get_overview(g.current_org["id"]))


@api_v2.route("/distributed/agents", methods=["POST"])
@tenant_auth("developer")
def distributed_register_agent():
    data = request.get_json() or {}
    agent = distributed_monitor.register_agent(g.current_org["id"], data.get("region", "india"), data.get("name"))
    return jsonify({"success": True, "agent": agent})


@api_v2.route("/distributed/probe", methods=["POST"])
@tenant_auth("developer")
def distributed_run_probe():
    data = request.get_json() or {}
    ok, res = distributed_monitor.run_central_probe(g.current_org["id"], data.get("url"), region=data.get("region", "india"))
    if not ok:
        return jsonify({"error": res}), 400
    return jsonify({"success": True, "probe": res})


@api_v2.route("/distributed/ingest", methods=["POST"])
@tenant_auth("developer")
def distributed_ingest():
    data = request.get_json() or {}
    if not data.get("url"):
        return jsonify({"error": "url is required"}), 400
    probe = distributed_monitor.ingest_probe(g.current_org["id"], data)
    return jsonify({"success": True, "probe": probe})


# ----------------------------------------------------------------------
# OpenTelemetry Service Dependency & Traces
# ----------------------------------------------------------------------
@api_v2.route("/otel/overview", methods=["GET"])
@tenant_auth("viewer")
def otel_overview():
    return jsonify(otel_service.get_overview())


@api_v2.route("/otel/test-trace", methods=["POST"])
@tenant_auth("developer")
def otel_emit_test_trace():
    otel_service.record_dependency_call("sitepulse-api", "mongodb-atlas" if mongodb_client.is_connected() else "local-json-store", 12.4, error=False)
    otel_service.record_dependency_call("sitepulse-api", "probe-worker", 48.2, error=False)
    return jsonify({"success": True, "overview": otel_service.get_overview()})


# ----------------------------------------------------------------------
# Advanced Incident Management & Notification Rules
# ----------------------------------------------------------------------
@api_v2.route("/incidents/<incident_id>/ack", methods=["POST"])
@tenant_auth("developer")
def ack_incident(incident_id):
    ok, res = incident_store.acknowledge_incident(incident_id, g.current_user, org_id=g.current_org["id"])
    if not ok:
        return jsonify({"error": res}), 404
    return jsonify({"success": True, "incident": res})


@api_v2.route("/incidents/<incident_id>/assign", methods=["POST"])
@tenant_auth("developer")
def assign_incident(incident_id):
    data = request.get_json() or {}
    assignee = (data.get("assignee") or "").strip()
    if not assignee:
        return jsonify({"error": "assignee is required"}), 400
    ok, res = incident_store.assign_incident(incident_id, assignee, g.current_user, org_id=g.current_org["id"])
    if not ok:
        return jsonify({"error": res}), 404
    return jsonify({"success": True, "incident": res})


@api_v2.route("/incidents/<incident_id>/comments", methods=["POST"])
@tenant_auth("developer")
def comment_incident(incident_id):
    data = request.get_json() or {}
    body = (data.get("body") or "").strip()
    if not body:
        return jsonify({"error": "Comment body is required"}), 400
    ok, res = incident_store.add_comment(incident_id, g.current_user, body, org_id=g.current_org["id"])
    if not ok:
        return jsonify({"error": res}), 404
    return jsonify({"success": True, "incident": res})


@api_v2.route("/incidents/<incident_id>/postmortem", methods=["POST"])
@tenant_auth("developer")
def postmortem_incident(incident_id):
    ok, res = incident_store.generate_postmortem(incident_id, g.current_user, org_id=g.current_org["id"])
    if not ok:
        return jsonify({"error": res}), 404
    return jsonify({"success": True, "postmortem": res})


@api_v2.route("/notification-rules", methods=["GET"])
@tenant_auth("viewer")
def list_notification_rules():
    return jsonify({"rules": incident_store.list_rules(g.current_org["id"])})


@api_v2.route("/notification-rules", methods=["POST"])
@tenant_auth("admin")
def create_notification_rule():
    data = request.get_json() or {}
    rule = incident_store.create_rule(g.current_org["id"], g.current_user, data)
    return jsonify({"success": True, "rule": rule})


@api_v2.route("/notification-rules/<rule_id>", methods=["DELETE"])
@tenant_auth("admin")
def delete_notification_rule(rule_id):
    if not incident_store.delete_rule(rule_id, g.current_org["id"]):
        return jsonify({"error": "Rule not found"}), 404
    return jsonify({"success": True})


# ----------------------------------------------------------------------
# SLA Analytics & Deployment Intelligence
# ----------------------------------------------------------------------
@api_v2.route("/sla/analytics", methods=["GET"])
@tenant_auth("viewer")
def sla_analytics():
    days = int(request.args.get("days", 30))
    org_id = g.current_org["id"]
    monitors = url_monitor.get_monitored_urls(org_id=org_id)
    incidents = incident_store.get_incidents(org_id=org_id)
    target = g.current_org.get("sla_target", 99.9)
    return jsonify(compute_sla_analytics(monitors, incidents, sla_target=target, window_days=days))


@api_v2.route("/deployments", methods=["GET"])
@tenant_auth("viewer")
def list_deployments():
    return jsonify({"deployments": deployment_tracker.list_deployments(g.current_org["id"])})


@api_v2.route("/deployments", methods=["POST"])
@tenant_auth("developer")
def record_deployment():
    data = request.get_json() or {}
    err_groups = log_intelligence.get_error_groups(org_id=g.current_org["id"], hours=1)
    recent_err_count = sum(g_item.get("count", 0) for g_item in err_groups)
    ok, res = deployment_tracker.record_deployment(
        g.current_org["id"],
        g.current_user,
        data,
        _metrics_ref,
        recent_error_count=recent_err_count,
    )
    if not ok:
        return jsonify({"error": res}), 400
    tenant_manager.record_audit(g.current_org["id"], g.current_user, "deployment.recorded", res["id"], {"version": res["version"], "regression": res["regression_detected"]})
    return jsonify({"success": True, "deployment": res})


@api_v2.route("/deployments/<dep_id>/rollback", methods=["POST"])
@tenant_auth("admin")
def rollback_deployment(dep_id):
    ok, res = deployment_tracker.rollback_deployment(dep_id, g.current_org["id"], g.current_user)
    if not ok:
        return jsonify({"error": res}), 404
    tenant_manager.record_audit(g.current_org["id"], g.current_user, "deployment.rolled_back", dep_id, {"version": res["version"]})
    return jsonify({"success": True, "deployment": res})


# ----------------------------------------------------------------------
# Platform Architecture Status
# ----------------------------------------------------------------------
@api_v2.route("/system/architecture-status", methods=["GET"])
@tenant_auth("viewer")
def architecture_status():
    return jsonify({
        "storage": mongodb_client.get_storage_status(),
        "queue": get_queue_status(),
        "docker_available": docker_monitor.get_snapshot().get("available", False),
        "otel": {"total_spans": otel_service.get_overview().get("total_spans", 0)},
        "llm_configured": bool(os.environ.get("LLM_API_KEY", "").strip()),
        "llm_model": os.environ.get("LLM_MODEL", "gpt-4o-mini") if os.environ.get("LLM_API_KEY", "").strip() else None,
        "stripe_configured": bool(os.environ.get("STRIPE_SECRET_KEY", "").strip()),
    })
