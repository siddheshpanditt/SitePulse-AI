# SitePulse AI 2.0

**“See Problems Before They Become Incidents.”**

An AI-powered autonomous infrastructure reliability and observability SaaS platform that detects, predicts, diagnoses, and helps resolve infrastructure failures before they impact users.

- **Repository:** https://github.com/siddheshpanditt/SitePulse-AI
- **Live Render Deployment:** https://sitepulse-ai-5i4k.onrender.com
- **Stack:** Python 3.11+ · Flask · Flask-SocketIO · GeventWebSocket · MongoDB Atlas (+ automatic Local JSON fallback) · Scikit-learn · OpenTelemetry · Docker SDK · Redis / Celery (optional worker scaling) · Chart.js

---

## Core Capabilities

1. **Advanced Monitoring Engine & API Testing (`backend/url_monitor.py`, `backend/api_tester.py`)**
   - HTTP/HTTPS endpoint checks with P50 / P95 / P99 latency percentiles, expected HTTP status codes, keyword checks, DNS resolution tracking, TCP port reachability, SSL certificate expiration countdowns, and maintenance windows.
   - Multi-method API Testing Engine supporting `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, custom headers, query params, JSON bodies, Bearer/API key auth, and response assertions.
2. **Docker Container Monitoring (`backend/docker_monitor.py`)**
   - Real-time container stats via Docker SDK for Python (`cpu_percent`, `memory_mb`, network I/O, restarts, crash detection, and gated container log inspection).
3. **Scikit-Learn Isolation Forest Anomaly Detection (`backend/anomaly_detector.py`)**
   - Multivariate anomaly detection across 6 live features (`cpu`, `memory`, `disk`, `network_speed`, `latency`, `failure_rate`) with explicit `insufficient_data` reporting until baseline sample requirements (20 samples) are met.
4. **Calibrated AI Failure Prediction (`backend/ai_predictor.py`)**
   - Sliding-window trend regression separating statistical risk scores (`0–100`) from logistic-calibrated failure probabilities (`0–98%`), confidence scoring, contributing factors, and risk timelines.
5. **AI Log Intelligence & Infrastructure Copilot (`backend/log_intelligence.py`, `backend/ai_copilot.py`)**
   - Centralized log ingestion, severity classification, stack-trace error grouping, secret redaction (`redact_secrets`), optional LLM integration (`LLM_API_KEY`), and a grounded conversational SRE Copilot backed by real telemetry tools.
6. **Allowlisted Autonomous Self-Healing (`backend/enhanced_self_healing.py`)**
   - 10-step controlled workflow (detect → analyze → root cause → strategy → validate allowlist → human approval gate → execute → verify → rollback → audit). Never runs arbitrary shell commands; includes cooldowns and an emergency kill switch.
7. **Distributed Global Monitoring & OpenTelemetry (`backend/distributed_monitor.py`, `backend/telemetry_otel.py`)**
   - Regional latency & availability comparisons across India (`ap-south-1`), USA (`us-east-1`), Europe (`eu-central-1`), and Singapore (`ap-southeast-1`), plus OpenTelemetry spans and service dependency edge metrics.
8. **Multi-Tenant SaaS, RBAC, Billing Plans & Security (`backend/tenant_manager.py`, `backend/security.py`, `backend/api_v2.py`)**
   - Organizations, projects, invitations, `owner > admin > developer > viewer` RBAC, SHA-256 scoped API keys, `FREE` / `PRO` / `BUSINESS` / `ENTERPRISE` quota enforcement, SLA analytics (MTTD/MTTR/Error Budget), Deployment regression tracking, per-org Public Status Pages (`/status/<org_slug>`), and strict SSRF + DNS-rebinding defenses.

---

## Quick Start

```bash
git clone https://github.com/siddheshpanditt/SitePulse-AI.git
cd SitePulse-AI
python3 -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python app.py
```

Open:
- **Landing Page:** http://localhost:5000/
- **Login / Sign Up:** http://localhost:5000/login
- **SaaS Dashboard (16 Modules):** http://localhost:5000/dashboard
- **Public Status Page:** http://localhost:5000/status-page
- **Health Check:** http://localhost:5000/health

Run tests:
```bash
pytest -v
```

---

## Architecture Overview

```
+-------------------------------------------------------------------------+
|                     SitePulse AI 2.0 Web UI & Clients                   |
|   Landing (/) · Auth (/login) · 16-Module Console (/dashboard) ·        |
|   Per-Tenant Status Page (/status/<org_slug>) · Socket.IO Live Stream   |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
|               Flask + Flask-SocketIO + Gunicorn Gevent Worker           |
|  - Security Middleware (SSRF/DNS Validator, Rate Limiter, CSP Headers)  |
|  - Multi-Tenant JWT / Scoped API Key Auth + RBAC + Plan Quotas          |
|  - API v1 Compatibility + /api/v2/* Blueprint                           |
|  - OpenTelemetry Span Instrumentation                                   |
+-------+-------------------------+-------------------------+-------------+
        |                         |                         |
        v                         v                         v
+---------------+        +------------------+      +----------------------+
| AI & ML Core  |        | Monitoring Mesh  |      | Recovery & Alerts    |
| - Isolation   |        | - HTTP/SSL/Port  |      | - Allowlisted Healer |
|   Forest      |        | - API Testing    |      |   + Human Approval   |
| - Calibrated  |        | - Docker SDK     |      |   + Kill Switch      |
|   Predictor   |        | - Regional Probe |      | - Email, Telegram,   |
| - Log Engine  |        | - Celery + Redis |      |   Slack, Discord,    |
| - AI Copilot  |        |   (optional)     |      |   Custom Webhooks    |
+-------+-------+        +--------+---------+      +----------+-----------+
        |                         |                           |
        +-------------------------+---------------------------+
                                  |
                                  v
+-------------------------------------------------------------------------+
|             Persistence Layer (Tenant-Isolated by org_id)               |
|    MongoDB Atlas (Primary with Pooling & Indexes)                       |
|    Automatic Local JSON Fallback (DATA_DIR/*.json when DB unset)        |
+-------------------------------------------------------------------------+
```

---

## Environment Variables

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `JWT_SECRET_KEY` | Yes (prod) | generated / dev | Secret key for signing JWT access & refresh tokens |
| `SECRET_KEY` | Yes (prod) | generated / dev | Flask session & Socket.IO secret |
| `MONGODB_URI` | Optional | empty | MongoDB Atlas URI; if unset or unreachable, falls back to local JSON |
| `MONGODB_DATABASE` | Optional | `sitepulse_ai` | MongoDB database name |
| `DEPLOYMENT_URL` | Optional | `https://google.com` | Primary health probe target |
| `PORT` | Optional | `5000` | Server listen port |
| `CORS_ORIGINS` | Optional | `*` | Allowed CORS & WebSocket origins |
| `LLM_API_KEY` | Optional | empty | OpenAI-compatible API key for AI Copilot & Log Explainer |
| `LLM_API_URL` | Optional | OpenAI URL | Chat completions endpoint URL |
| `LLM_MODEL` | Optional | `gpt-4o-mini` | Model name for external LLM calls |
| `REDIS_URL` | Optional | empty | Redis URL for distributed rate limiting, caching & Celery |
| `CELERY_BROKER_URL` | Optional | empty | Celery broker URL for standalone `worker.py` processes |
| `ALLOW_DOCKER_CONTROL` | Optional | `false` | Enables Docker container restarts after approval when `true` |
| `DEFAULT_SAAS_PLAN` | Optional | `PRO` | Default plan assigned to newly created personal workspaces |
| `DATA_DIR` | Optional | `.` | Directory for local JSON fallback persistence |
| `SMTP_SERVER`, `SMTP_PORT`, `EMAIL_USER`, `EMAIL_PASSWORD`, `ADMIN_EMAIL` | Optional | — | SMTP email alerting |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Optional | — | Telegram bot notifications |
| `WEBHOOK_URL` | Optional | — | Slack / Discord / custom JSON webhook |

---

## Documentation Index

- [Project Structure](PROJECT_STRUCTURE.md)
- [Architecture Guide](docs/ARCHITECTURE.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Installation Guide](docs/INSTALLATION.md)
- [Deployment Guide (Render / Docker / Workers)](docs/DEPLOYMENT.md)
- [Security Architecture](docs/SECURITY.md)
- [Contributing Guide](docs/CONTRIBUTING.md)
- [Changelog](docs/CHANGELOG.md)
- [Configuration Reference](docs/configuration.md)
- [Troubleshooting](docs/troubleshooting.md)
- [User Guide](docs/user-guide.md)

---

## License & Author

- Author: [AUTHOR.md](AUTHOR.md)
- License: [LICENSE](LICENSE)
