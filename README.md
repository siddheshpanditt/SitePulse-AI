<div align="center">

# ⚡ SitePulse AI 2.0

### *"See Problems Before They Become Incidents."*

**AI-Powered Autonomous Infrastructure Observability & Reliability SaaS Platform**

[![Live Demo](https://img.shields.io/badge/Live%20Platform-Render%202.0-10B981?style=for-the-badge&logo=render&logoColor=white)](https://sitepulse-ai-5i4k.onrender.com)
[![GitHub CI](https://img.shields.io/github/actions/workflow/status/siddheshpanditt/SitePulse-AI/ci.yml?branch=main&style=for-the-badge&label=CI%20Pytest)](https://github.com/siddheshpanditt/SitePulse-AI/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](requirements.txt)
[![MongoDB Atlas](https://img.shields.io/badge/MongoDB-Atlas%20%2B%20JSON%20Fallback-47A248?style=for-the-badge&logo=mongodb&logoColor=white)](backend/mongodb_client.py)
[![OpenTelemetry](https://img.shields.io/badge/OpenTelemetry-Tracing-425CC7?style=for-the-badge&logo=opentelemetry&logoColor=white)](backend/telemetry_otel.py)
[![Scikit-Learn](https://img.shields.io/badge/ML-Isolation%20Forest-F7931E?style=for-the-badge&logo=scikit-learn&logoColor=white)](backend/anomaly_detector.py)

<p align="center">
  <a href="https://sitepulse-ai-5i4k.onrender.com"><strong>🌐 Live App</strong></a> •
  <a href="#-system-architecture"><strong>🏗️ Architecture</strong></a> •
  <a href="#-16-observability-modules"><strong>🧩 16 Modules</strong></a> •
  <a href="#-security--self-healing"><strong>🛡️ Security</strong></a> •
  <a href="#-quick-start"><strong>🚀 Quick Start</strong></a> •
  <a href="docs/API_DOCUMENTATION.md"><strong>📡 API Docs</strong></a>
</p>

</div>

---

> [!IMPORTANT]
> **What Makes SitePulse AI 2.0 Different?**
> Instead of static mockups or shell-unsafe scripts, SitePulse AI unifies **16 real operational consoles** behind a **multi-tenant RBAC control plane**, **SSRF + DNS-rebinding defenses**, **Scikit-learn Isolation Forest** anomaly detection, **logistic-calibrated failure prediction**, **OpenTelemetry tracing**, and an **allowlisted 10-step self-healing pipeline** with human approval gates and an emergency kill switch.

---

## 🏗️ System Architecture

```mermaid
flowchart TB
    subgraph Clients["1. Web UI & Public Status Pages"]
        LP["Landing Page (/)"]
        AUTH["Auth / Onboarding (/login)"]
        DASH["16-Module SaaS Console (/dashboard)"]
        STAT["Per-Tenant Status Page (/status/&lt;org_slug&gt;)"]
    end

    subgraph ControlPlane["2. Flask + Gunicorn Gevent Control Plane"]
        API["Flask REST + /api/v2 Blueprint + Socket.IO"]
        TENANT["Tenant Isolation (org_id) · RBAC · Quotas"]
        SEC["SSRF & DNS Rebind Guard · Rate Limiter · CSP"]
        OTEL["OpenTelemetry HTTP & Dependency Tracer"]
    end

    subgraph Workers["3. Probing, Containers & Background Tasks"]
        HTTP["URL Monitor (HTTP/SSL/Port/P99)"]
        APIT["API Testing Engine (GET..DELETE + JSON Assertions)"]
        DOCK["Docker SDK Container Monitor"]
        DIST["Distributed Multi-Region Probes (IN/US/EU/SG)"]
        QUEUE["Celery + Redis Worker (Gevent Fallback)"]
    end

    subgraph Intelligence["4. AI Engines & Controlled Recovery"]
        IF["Isolation Forest Anomaly Engine (6 Features)"]
        PRED["Calibrated Failure Predictor (Score vs Prob)"]
        LOGS["Log Clustering & Grounded AI Copilot"]
        HEAL["10-Step Allowlisted Self-Healer + Kill Switch"]
    end

    subgraph Storage["5. Persistence & Alert Delivery"]
        MDB[("MongoDB Atlas (Indexed Tenant Collections)")]
        JSON[("Automatic Local JSON Fallback (DATA_DIR)")]
        ALERTS["Email · Telegram · Slack · Discord · Webhooks"]
    end

    Clients <-->|"HTTPS / WebSockets"| API
    API --> TENANT --> SEC
    API --> OTEL
    API --> Workers
    Workers --> Intelligence
    API --> Storage
    Intelligence --> Storage
    HEAL --> ALERTS
```

---

## 🛡️ Security & Self-Healing

### Multi-Tenant Isolation & SSRF Request Flow

```mermaid
sequenceDiagram
    autonumber
    actor User as Engineering User
    participant API as Flask + api_v2 Blueprint
    participant Auth as Tenant Context (JWT / X-API-Key)
    participant SSRF as SSRF & DNS Rebind Guard
    participant Store as MongoDB Atlas / Local JSON

    User->>API: POST /api/v2/api-tests (X-Organization-Id)
    API->>Auth: Verify JWT or SHA-256 API Key + Membership
    alt Non-member org access
        Auth-->>User: 403 Forbidden (Cross-Tenant Denied)
    else Authorized (role >= developer & within quota)
        API->>SSRF: validate_safe_url() + revalidate_dns_before_connect()
        alt Localhost / 169.254.169.254 / Private CIDR / Non-HTTP
            SSRF-->>User: 400 Blocked Restricted Target
        else Verified Public Target
            API->>Store: Persist & execute scoped by org_id
            Store-->>User: 200 OK (Latency, Status, Assertions)
        end
    end
```

### 10-Step Allowlisted Autonomous Self-Healing Workflow

```mermaid
flowchart LR
    S1["1. Detect Failure"] --> S2["2. Analyze Telemetry"]
    S2 --> S3["3. Root Cause"]
    S3 --> S4["4. Repair Strategy"]
    S4 --> S5{"5. Allowlisted &<br/>Cooldown OK?"}
    S5 -- No / Kill Switch --> ABORT["Blocked & Audited"]
    S5 -- Yes --> S6{"6. Destructive or<br/>Approval Gate?"}
    S6 -- Yes --> WAIT["pending_approval<br/>(Admin Gate)"]
    WAIT -- Approved --> S7["7. Execute Safe Action"]
    S6 -- Auto-Safe --> S7
    S7 --> S8{"8. Verify<br/>Recovery"}
    S8 -- Pass --> S10["10. Record Tenant Audit"]
    S8 -- Fail --> S9["9. Auto Rollback & Escalate"] --> S10
```

---

## 🧩 16 Observability Modules

| # | Module | Backend Engine | Capabilities |
| :-: | :--- | :--- | :--- |
| **1** | **Overview** | [`backend/app.py`](backend/app.py) | Live KPI cards, WebSocket telemetry charts, uptime & AI risk summary |
| **2** | **Monitors** | [`backend/url_monitor.py`](backend/url_monitor.py) | HTTP/HTTPS probes, `P50`/`P95`/`P99`, SSL expiry, keyword & maintenance mode |
| **3** | **API Testing** | [`backend/api_tester.py`](backend/api_tester.py) | `GET/POST/PUT/PATCH/DELETE`, headers, query params, bodies, JSON assertions |
| **4** | **Infrastructure & SLA** | [`backend/sla_analytics.py`](backend/sla_analytics.py) | Host CPU/RAM/Disk/Net, `99%–99.99%` error budgets, MTTD & MTTR |
| **5** | **Docker Monitoring** | [`backend/docker_monitor.py`](backend/docker_monitor.py) | Container CPU/RAM/net/restarts telemetry & guarded log inspection |
| **6** | **Logs Explorer** | [`backend/log_intelligence.py`](backend/log_intelligence.py) | Log ingestion, severity classifier, error clustering, AI explanations |
| **7** | **AI Insights** | [`backend/anomaly_detector.py`](backend/anomaly_detector.py)<br/>[`backend/ai_predictor.py`](backend/ai_predictor.py) | Scikit-learn `IsolationForest` + statistical risk vs calibrated probability |
| **8** | **AI Copilot** | [`backend/ai_copilot.py`](backend/ai_copilot.py) | Telemetry-grounded SRE Q&A with secret redaction & tool transparency |
| **9** | **Incidents** | [`backend/incident_store.py`](backend/incident_store.py) | Deduplication, ack, assign, comments, postmortems & notification rules |
| **10** | **Self-Healing** | [`backend/enhanced_self_healing.py`](backend/enhanced_self_healing.py) | Allowlisted playbooks, approvals, rollback, cooldowns & kill switch |
| **11** | **Distributed Monitoring** | [`backend/distributed_monitor.py`](backend/distributed_monitor.py) | Global regional probe comparison (`India`, `USA`, `Europe`, `Singapore`) |
| **12** | **OpenTelemetry** | [`backend/telemetry_otel.py`](backend/telemetry_otel.py) | OTel SDK span exporter, trace inspector & service dependency graph |
| **13** | **Deployments** | [`backend/deployment_tracker.py`](backend/deployment_tracker.py) | Release tracking, pre/post latency & error deltas, regression flags |
| **14** | **Reports** | [`backend/report_store.py`](backend/report_store.py) | Automated daily/weekly uptime summaries with JSON & CSV export |
| **15** | **Team & Organization** | [`backend/tenant_manager.py`](backend/tenant_manager.py) | Multi-org workspaces, projects, RBAC roles, scoped API keys, billing plans |
| **16** | **Settings** | [`backend/notification_service.py`](backend/notification_service.py) | SMTP Email, Telegram, Slack/Discord/Webhooks, DB & worker status |

---

## 💳 SaaS Plan Quotas (`tenant_manager.py`)

| Tier | Monitors | API Tests | Members | Projects | Retention | Key Highlights |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **FREE** (`$0/mo`) | 5 | 5 | 2 | 2 | 7 days | Uptime monitoring, Public Status Page, Email & Webhook alerts |
| **PRO** (`$29/mo`) | 25 | 25 | 10 | 5 | 30 days | Log Intelligence, Docker telemetry, AI Insights & Copilot, OTel |
| **BUSINESS** (`$99/mo`) | 100 | 100 | 50 | 20 | 90 days | Distributed regional probes, full team collaboration, Self-Healing |
| **ENTERPRISE** | 1,000 | 1,000 | 500 | 100 | 365 days | Extended audit logs, high quotas, custom integrations |

---

## 🚀 Quick Start

```bash
# 1. Clone & enter repository
git clone https://github.com/siddheshpanditt/SitePulse-AI.git
cd SitePulse-AI

# 2. Setup virtual environment & install dependencies
python3 -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt

# 3. Configure environment variables
cp .env.example .env

# 4. Run locally (uses local JSON fallback if MONGODB_URI is blank)
python app.py
```

Open in browser:
- **Landing Page:** `http://localhost:5000/`
- **Sign In / Sign Up:** `http://localhost:5000/login`
- **16-Module Console:** `http://localhost:5000/dashboard`
- **Public Status Page:** `http://localhost:5000/status-page`
- **Health JSON:** `http://localhost:5000/health`

<details>
<summary><strong>Production Commands (Gunicorn GeventWebSocket + Optional Celery Worker)</strong></summary>

```bash
# Web & WebSocket Server (used by Render & Procfile)
gunicorn -c gunicorn.conf.py -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 --bind 0.0.0.0:$PORT --timeout 120 app:app

# Optional Distributed Worker (when REDIS_URL / CELERY_BROKER_URL are set)
celery -A worker.celery_app worker --beat --loglevel=info
```

</details>

---

## 🧪 Automated Testing & CI

Tests run hermetically with isolated temporary `DATA_DIR` storage via [`.github/workflows/ci.yml`](.github/workflows/ci.yml):

```bash
pytest -v
```

- [`tests/test_security_ssrf.py`](tests/test_security_ssrf.py) — SSRF/metadata/scheme blocking, secret redaction, HMAC signatures, rate limiter & security headers
- [`tests/test_auth_and_tenants.py`](tests/test_auth_and_tenants.py) — JWT auth/refresh, cross-tenant `403` isolation, RBAC, scoped API keys & plan quotas
- [`tests/test_monitoring_and_api_tester.py`](tests/test_monitoring_and_api_tester.py) — Monitor CRUD, maintenance mode, `P95`/`P99` & multi-method JSON API assertions
- [`tests/test_ai_and_healing.py`](tests/test_ai_and_healing.py) — Isolation Forest baseline + spike detection, calibrated predictor, Copilot & healing kill switch
- [`tests/test_enterprise_modules.py`](tests/test_enterprise_modules.py) — Incident workflows, postmortems, SLA MTTD/MTTR, distributed probes, OTel & deployments
- [`tests/test_websocket_and_app.py`](tests/test_websocket_and_app.py) — Landing/auth/status routes & Socket.IO real-time telemetry tests

---

## ⚙️ Key Environment Variables

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `JWT_SECRET_KEY`, `SECRET_KEY` | Production | auto / dev | Signing secrets for JWT & Flask sessions |
| `MONGODB_URI` | Optional | empty | MongoDB Atlas URI (falls back cleanly to `DATA_DIR` JSON if unset) |
| `MONGODB_DATABASE` | Optional | `sitepulse_ai` | MongoDB database name |
| `LLM_API_KEY`, `LLM_MODEL` | Optional | empty / `gpt-4o-mini` | OpenAI-compatible key for AI Copilot & Log Intelligence |
| `REDIS_URL`, `CELERY_BROKER_URL` | Optional | empty | Redis rate-limit/cache & Celery task queue |
| `ALLOW_DOCKER_CONTROL` | Optional | `false` | Enables Docker container restarts after admin approval when `true` |
| `EMAIL_*`, `TELEGRAM_*`, `WEBHOOK_URL` | Optional | empty | SMTP Email, Telegram, Slack, Discord & custom webhooks |

> [!TIP]
> See [`.env.example`](.env.example) and [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) for Render Blueprint one-click deployment & MongoDB Atlas IP setup.

---

## 📚 Documentation Index

- [Project Structure](PROJECT_STRUCTURE.md)
- [Architecture Guide](docs/ARCHITECTURE.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Installation Guide](docs/INSTALLATION.md)
- [Render Deployment Guide](docs/DEPLOYMENT.md)
- [Security Architecture](docs/SECURITY.md)
- [Contributing Guide](docs/CONTRIBUTING.md)
- [Changelog](docs/CHANGELOG.md)

---

<div align="center">
  Built & maintained by <a href="AUTHOR.md"><strong>Siddhesh Pandit</strong></a> · Licensed under <a href="LICENSE">MIT License</a>
</div>
