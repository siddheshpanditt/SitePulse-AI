# SitePulse AI 2.0 Architecture

## 1. High-Level System Design

SitePulse AI 2.0 follows a modular control-plane + intelligence-plane architecture built around Python Flask, Flask-SocketIO (`GeventWebSocketWorker`), MongoDB Atlas, and an automatic local JSON persistence fallback:

1. **Presentation & Real-Time Layer (`frontend/`)**
   - `landing.html` (`/`): Public product landing page with feature overview, architecture diagram, security boundaries, and plan comparison.
   - `auth.html` (`/login`, `/signup`): JWT authentication, refresh tokens, and organization onboarding.
   - `dynamic_dashboard.html` (`/dashboard`): Single-page 16-module SaaS observability console powered by `/api/v2/*`, REST endpoints, Chart.js, and Socket.IO WebSockets.
   - `status_page.html` (`/status-page`, `/status/<org_slug>`): Sanitized, tenant-scoped public availability & incident feed.

2. **Control Plane & Tenant Security (`backend/app.py`, `backend/api_v2.py`, `backend/tenant_manager.py`, `backend/security.py`)**
   - Every authenticated request passes `resolve_tenant_context()`, supporting both JWT (`Authorization: Bearer ...`) and SHA-256 hashed scoped API keys (`X-API-Key: sp_live_...`), alongside optional workspace selection via `X-Organization-Id`.
   - Membership verification rejects unauthorized cross-organization access with `HTTP 403` and enforces hierarchical RBAC (`viewer < developer < admin < owner`).
   - All user-supplied monitoring/webhook URLs undergo strict SSRF validation (`validate_safe_url`) and pre-connection DNS rebinding checks (`revalidate_dns_before_connect`).

3. **Monitoring & Telemetry Ingestion**
   - `url_monitor.py`: Tracks endpoint status, status codes, expected keywords, SSL validity, maintenance windows, and P50/P95/P99 latency percentiles.
   - `api_tester.py`: Executes parameterized HTTP `GET/POST/PUT/PATCH/DELETE` API tests with nested JSON key validation.
   - `docker_monitor.py`: Inspects container health, CPU, memory, network I/O, and restart counts via Docker SDK (`docker.from_env()`).
   - `distributed_monitor.py`: Collects and compares regional availability and latency (`india`, `usa`, `europe`, `singapore`).
   - `telemetry_otel.py`: Captures OpenTelemetry spans (`InMemoryObservabilityExporter`) on HTTP requests and service-to-service calls to build dependency graphs and error rates.

4. **AI Intelligence & Self-Healing**
   - `anomaly_detector.py`: Uses Scikit-learn `IsolationForest` + Pandas/NumPy over 6 telemetry dimensions (`cpu`, `memory`, `disk`, `network_speed`, `latency`, `failure_rate`). Transparently reports `insufficient_data` until 20 baseline samples exist.
   - `ai_predictor.py`: Uses sliding-window linear regression slopes to compute an integer `statistical_risk_score` (`0–100`), calibrated separately into a failure probability (`0.01–0.98`) via logistic calibration.
   - `log_intelligence.py` & `ai_copilot.py`: Cluster duplicate logs by normalized stack signature, mask credentials before persistence or LLM transmission, and provide grounded telemetry Q&A.
   - `enhanced_self_healing.py`: Executes strictly allowlisted recovery playbooks with 10 audited steps, cooldowns, optional human approval gates (`pending_approval`), post-execution verification, rollback, and an instant kill switch.

5. **Persistence & Worker Scaling**
   - **Primary Store (`mongodb_client.py`):** MongoDB Atlas with indexed tenant collections (`users`, `monitored_urls`, `check_history`, `incidents`, `reports`, `organizations`, `invitations`, `api_keys`, `audit_logs`, `api_tests`, `anomalies`, `app_logs`, `healing_audit`, `distributed_agents`, `otel_spans`, `deployments`, `notification_rules`).
   - **Zero-Config Fallback:** If `MONGODB_URI` is empty or unreachable (e.g., network/firewall restricted), every manager automatically reads/writes atomic JSON files inside `DATA_DIR`.
   - **Background Execution (`task_queue.py`, `worker.py`):** Runs in-process gevent background greenlets by default for single-container Render free-tier deployments, or offloads scheduled probing and caching when `REDIS_URL` / `CELERY_BROKER_URL` are configured.
