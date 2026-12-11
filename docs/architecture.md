# 🏗️ System Architecture

## Overview

SitePulse AI is built with a modular observability and self-healing architecture supporting real-time WebSocket telemetry, AI failure prediction, multi-channel alerting, and dual-mode persistence.

## Architecture Components

### Production Server & Lifecycle
- **app.py**: Root WSGI/CLI entrypoint exposing `app` and `socketio` for Gunicorn or standalone execution.
- **gunicorn.conf.py**: Runs `gevent.monkey.patch_all()` before importing the application and initializes background monitoring via `post_worker_init`.

### Backend (`backend/`)
- **app.py**: Main Flask + SocketIO server, REST API routes, JWT authentication, and ProxyFix middleware.
- **websocket_handlers.py**: Real-time Socket.IO event handlers (`connect`, `disconnect`, `request_status`, `new_log`).
- **url_monitor.py**: HTTP/HTTPS availability probing, SSL certificate expiry countdown, pause/resume maintenance mode, and P50/P95 latency percentile calculation.
- **incident_store.py**: Incident timeline and daily/weekly report persistence with MongoDB and JSON fallback.
- **advanced_monitor.py**: SSL certificate, DNS resolution, TCP port, and HTTP header diagnostics.
- **ai_predictor.py**: Sliding-window failure probability forecasting and automated root-cause analysis.
- **intelligent_alerting.py**: Alert fingerprinting, deduplication, and alert-storm suppression.
- **enhanced_self_healing.py**: Automated memory, CPU, network, service, and disk remediation strategies.
- **notification_service.py**: Multi-channel notifications via Email (SMTP), Telegram Bot, and Slack/Discord/Custom Webhooks.
- **mongodb_client.py**: Pooled MongoDB Atlas client (`sitepulse_ai`) with automatic collection/index initialization.
- **local_auth.py**: PBKDF2 password hashing and user authentication (MongoDB + `users.json` fallback).
- **production_logging.py**: Rotating application, security, audit, and performance logs.
- **deposit_monitor.py**: Financial balance and runway tracking.

### Frontend (`frontend/`)
- **auth.html**: Split-screen SaaS login & account registration UI with Dark/Light theme toggle.
- **dynamic_dashboard.html**: Persistent sidebar observability workspace with live Chart.js visualizations and Socket.IO updates.
- **status_page.html**: Public-facing unauthenticated status page (`/status-page`) backed by `GET /api/public-status`.

## Data Flow

1. **Monitoring Loop**: Collects host telemetry (`psutil`) and probes primary + due endpoint monitors every 3 seconds via `socketio.start_background_task`.
2. **AI Analysis**: Feeds CPU, memory, and latency history into `AIPredictor` for failure risk scoring.
3. **Incident & Alert Processing**: State transitions (`operational` ↔ `degraded` / `down`) create or resolve incidents in `incident_store`, apply `IntelligentAlerting`, and dispatch Email/Telegram/Webhook alerts.
4. **Self-Healing**: High risk scores or resource thresholds trigger `EnhancedSelfHealing`.
5. **WebSocket Broadcasts**: Pushes `metrics_update`, `monitors_update`, `incident_update`, and `new_log` to connected dashboard clients.
6. **Persistence**: Writes users, monitors, check history, incidents, and reports to MongoDB Atlas when connected, or seamlessly falls back to local JSON files.
