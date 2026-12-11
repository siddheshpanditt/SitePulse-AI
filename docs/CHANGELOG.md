# Changelog — SitePulse AI

## v2.0.0 — Production AI Infrastructure Observability SaaS

### Added
- **Multi-Tenant SaaS Architecture (`tenant_manager.py`, `api_v2.py`):** Organizations, projects, workspace invitations, RBAC (`owner`, `admin`, `developer`, `viewer`), SHA-256 scoped API keys, audit trail, and `FREE`/`PRO`/`BUSINESS`/`ENTERPRISE` plan quotas.
- **Security Hardening (`security.py`):** SSRF validation blocking private/loopback/metadata IPs and non-HTTP schemes, pre-connect DNS rebinding & redirect checks, credential redaction, HMAC webhook verification, sliding-window rate limiter, and security headers (`CSP`, `nosniff`, `X-Frame-Options`).
- **API Testing Engine (`api_tester.py`):** Multi-method `GET/POST/PUT/PATCH/DELETE` request builder, headers, query params, JSON bodies, auth tokens, JSON path assertions, and scheduled execution.
- **Docker Container Monitoring (`docker_monitor.py`):** Docker SDK telemetry (CPU, RAM, network, restarts, logs) with disabled-control safe default.
- **Scikit-Learn Isolation Forest Anomaly Engine (`anomaly_detector.py`):** Multivariate time-series anomaly scoring over 6 features with explicit `insufficient_data` threshold reporting.
- **AI Log Intelligence & Infrastructure Copilot (`log_intelligence.py`, `ai_copilot.py`):** Duplicate error signature clustering, severity classification, optional LLM explanations with secret scrubbing, and tool-grounded SRE Q&A.
- **Allowlisted Self-Healing Engine (`enhanced_self_healing.py`):** 10-step auditable workflow, human approval gates for destructive actions, cooldowns, verification, rollback, and emergency kill switch.
- **Distributed Monitoring (`distributed_monitor.py`) & OpenTelemetry (`telemetry_otel.py`):** Multi-region probes (`india`, `usa`, `europe`, `singapore`) plus OpenTelemetry HTTP/dependency span graphs.
- **SLA Analytics (`sla_analytics.py`) & Deployment Intelligence (`deployment_tracker.py`):** Error budget remaining, MTTD/MTTR, deployment health comparison, regression flags, and rollbacks.
- **Redis & Celery Scaling (`task_queue.py`, `worker.py`):** Optional Redis cache + Celery worker with transparent gevent in-process fallback.
- **Full SaaS UI (`frontend/landing.html`, 16-section `frontend/dynamic_dashboard.html`, `/status/<org_slug>`):** B2B landing page, split auth view, 16-module dark-first workspace UI, and tenant-scoped public status pages.
- **Testing & CI (`tests/`, `.github/workflows/ci.yml`):** Automated `pytest` suite covering security, RBAC/tenant isolation, monitoring, ML engines, self-healing safety, and WebSockets.

### Changed
- **AI Predictor (`ai_predictor.py`):** Explicitly separated integer `statistical_risk_score` (`0–100`) from logistic-calibrated `probability` and confidence metrics.
- **Incident Store (`incident_store.py`) & URL Monitor (`url_monitor.py`):** Added deduplication, acknowledgements, assignments, comments, postmortems, notification rules, P99 latency, keyword checks, and maintenance windows.
- **MongoDB Client (`mongodb_client.py`):** Added 12 tenant-indexed collections while preserving full offline/local JSON fallback.

## v1.0.0 — Rebrand & Render Production Foundation
- Rebranded project cleanly to **SitePulse AI** and prepared Gunicorn + `GeventWebSocketWorker` (`gunicorn.conf.py`, `render.yaml`, `Procfile`).
