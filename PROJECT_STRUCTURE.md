# SitePulse AI 2.0 — Project Structure

```
SitePulse-AI/
├── app.py                          # Production entrypoint (early gevent monkey patch + app export)
├── worker.py                       # Standalone Celery worker & beat entrypoint (optional Redis scaling)
├── gunicorn.conf.py                # Gunicorn worker config (gevent patch + post_worker_init)
├── render.yaml                     # Render Blueprint deployment spec
├── Procfile                        # Process command for Render / Railway / Heroku
├── requirements.txt                # Production Python dependencies
├── requirements-dev.txt            # Development & testing dependencies (-r requirements.txt + pytest)
├── .env.example                    # Environment variable template (no real secrets)
├── .github/
│   └── workflows/
│       └── ci.yml                  # GitHub Actions CI running pytest
├── backend/
│   ├── app.py                      # Main Flask application, auth, v1 endpoints, WS & background tasks
│   ├── api_v2.py                   # Multi-tenant /api/v2/* Blueprint (RBAC, Orgs, AI, OTel, SLA, Deploy)
│   ├── security.py                 # SSRF & DNS rebinding protection, secret redaction, HMAC, rate limiter, CSP
│   ├── tenant_manager.py           # Multi-tenant orgs, projects, RBAC roles, scoped API keys, billing plans, audit
│   ├── mongodb_client.py           # MongoDB Atlas connection pool + index bootstrap + JSON fallback bridge
│   ├── local_auth.py               # User registration & Werkzeug password hashing persistence
│   ├── url_monitor.py              # HTTP/HTTPS/SSL/Keyword/Maintenance monitoring & P50/P95/P99 metrics
│   ├── api_tester.py               # Multi-method (GET/POST/PUT/PATCH/DELETE) API contract testing engine
│   ├── advanced_monitor.py         # DNS resolution, SSL certificate details, and TCP port reachability checks
│   ├── docker_monitor.py           # Docker SDK container telemetry & guarded inspection
│   ├── anomaly_detector.py         # Scikit-learn Isolation Forest multivariate telemetry anomaly engine
│   ├── ai_predictor.py             # Sliding-window statistical risk scoring & logistic-calibrated probabilities
│   ├── log_intelligence.py         # Log ingestion, severity classification, stack clustering, AI explainer
│   ├── ai_copilot.py               # Grounded SRE Infrastructure Copilot backed by live workspace tools
│   ├── enhanced_self_healing.py    # 10-step allowlisted self-healing pipeline with approvals & kill switch
│   ├── distributed_monitor.py      # Multi-region probe orchestration & regional latency comparisons
│   ├── telemetry_otel.py           # OpenTelemetry SDK tracer, span exporter & service dependency mapper
│   ├── incident_store.py           # Incident deduplication, ack/assign/comments/postmortems & notif rules
│   ├── sla_analytics.py            # Uptime %, downtime duration, error budgets, MTTD, and MTTR
│   ├── deployment_tracker.py       # Release tracking, pre/post health diff & regression detection
│   ├── task_queue.py               # Optional Redis cache & Celery task queue with gevent fallback
│   ├── intelligent_alerting.py     # Alert deduplication & suppression fatigue guard
│   ├── notification_service.py     # SMTP Email, Telegram, Slack, Discord & custom JSON webhooks
│   ├── report_store.py             # Daily & weekly uptime report persistence
│   ├── deposit_monitor.py          # Optional Spheron compute balance monitor
│   ├── production_logging.py       # Structured JSON audit & performance loggers
│   ├── websocket_handlers.py       # Flask-SocketIO real-time telemetry event handlers
│   └── daily_report.py             # Automated daily/weekly report calculation helpers
├── frontend/
│   ├── landing.html                # Public B2B SaaS landing page (/)
│   ├── auth.html                   # Split-screen SaaS Sign In & Create Account page (/login)
│   ├── dynamic_dashboard.html      # 16-module authenticated observability console (/dashboard)
│   ├── status_page.html            # Public & per-tenant status page (/status-page, /status/<org_slug>)
│   ├── simple_dashboard.html       # Lightweight dashboard view (/simple)
│   └── static/                     # Frontend static assets
├── templates/
│   └── index.html                  # Classic health template (/basic)
├── tests/
│   ├── conftest.py                 # Isolated temporary DATA_DIR & test fixtures
│   ├── test_security_ssrf.py       # SSRF, DNS rebind, secret redaction, HMAC, rate limiting, security headers
│   ├── test_auth_and_tenants.py    # Signup/login/refresh, cross-tenant 403 isolation, RBAC, API keys, quotas
│   ├── test_monitoring_and_api_tester.py # Monitor CRUD, P95/P99, API test methods & JSON assertions
│   ├── test_ai_and_healing.py      # Isolation Forest, calibrated probability, log grouping, Copilot, kill switch
│   ├── test_enterprise_modules.py  # SLA MTTD/MTTR, incidents, distributed probes, OTel, deployments, Docker
│   └── test_websocket_and_app.py   # Landing/auth/status routes & Socket.IO real-time tests
└── docs/                           # Architecture, API, Security, Installation, Deployment, Contributing docs
```
