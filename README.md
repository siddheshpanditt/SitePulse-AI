# ⚡ SitePulse AI

**Real-Time Full-Stack Observability, Endpoint Monitoring & Autonomous Self-Healing Platform**

[![Live Demo](https://img.shields.io/badge/Live%20App-Render-6366f1?style=for-the-badge)](https://sitepulse-ai-5i4k.onrender.com)
[![Public Status](https://img.shields.io/badge/Status%20Page-Live-10b981?style=for-the-badge)](https://sitepulse-ai-5i4k.onrender.com/status-page)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask%20%2B%20Socket.IO-Real--Time-000000?style=for-the-badge&logo=flask)](https://flask.palletsprojects.com/)
[![MongoDB](https://img.shields.io/badge/MongoDB-Atlas%20%2B%20JSON%20Fallback-47A248?style=for-the-badge&logo=mongodb&logoColor=white)](https://www.mongodb.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)

**Created by:** [Siddhesh Pandit](https://github.com/siddheshpanditt) &bull; **Repository:** [siddheshpanditt/SitePulse-AI](https://github.com/siddheshpanditt/SitePulse-AI)

---

## 🌐 Live Deployment

- **Observability Dashboard:** [https://sitepulse-ai-5i4k.onrender.com](https://sitepulse-ai-5i4k.onrender.com)
- **Public Status Page (No Login Required):** [https://sitepulse-ai-5i4k.onrender.com/status-page](https://sitepulse-ai-5i4k.onrender.com/status-page)

> Register an account via the **Create Account** tab on the login page to access the full observability workspace.

---

## ✨ What Was Built

SitePulse AI is an end-to-end website reliability and infrastructure observability platform built with a dark-first SaaS interface (inspired by Better Stack, Linear, and Vercel), real-time WebSocket telemetry, predictive AI risk scoring, and dual-mode persistence.

### Core Capabilities

- **Real-Time Observability Dashboard (`/dashboard`)**
  - Live **3-second WebSocket telemetry** (`Flask-SocketIO` + `geventwebsocket`) updating CPU, Memory, Disk, Network I/O, Health Score, and Response Time Trend charts.
  - Persistent sidebar workspace (`Overview`, `Monitors`, `Incidents & Alerts`, `AI Insights`, `System Telemetry`, `Reports`, `Settings`) with **Dark / Light theme** persistence.
  - Top-bar live **WebSocket status** and **Storage Mode** indicators (`MongoDB Connected` vs `Local Fallback`).

- **Endpoint, SSL & Percentile Diagnostics**
  - Monitor any HTTP/HTTPS URL with configurable **check intervals** and **expected HTTP status codes**.
  - **20-check status history bars** (`Operational`, `Degraded`, `Down`, `Paused`), **Pause / Resume** maintenance toggle, and real-time search/filtering.
  - **SSL Certificate Inspection** with automated expiration countdown (`days_remaining`, issuer, validity).
  - **Deep Monitor Diagnostics Modal** (`GET /monitor-details`) showing **P50 / P95 / Min / Max latency percentiles**, per-monitor sparkline chart, DNS IP resolution, and port availability.

- **Public Status Page (`/status-page`)**
  - Unauthenticated, shareable status page backed by `GET /api/public-status` showing overall service health, sanitized component uptime bars, average latency, and public incident history.

- **AI Failure Prediction & Autonomous Self-Healing**
  - Sliding-window trend analysis (`ai_predictor.py`) predicting failure probability, confidence, and contributing risk factors.
  - Automated root-cause diagnostics (`POST /ai/root-cause`) and proactive/manual self-healing strategies (`enhanced_self_healing.py`, `POST /fix`, `POST /ai/proactive-heal`).

- **Incident Timeline & Multi-Channel Alerting**
  - Automatic incident creation and resolution on monitor state transitions with deduplication and alert-storm suppression (`intelligent_alerting.py`).
  - Instant alerts via **Email (SMTP)**, **Telegram Bot**, and **Slack / Discord / Custom JSON Webhooks** (`WEBHOOK_URL`).

- **Uptime Reports & Audit Logging**
  - On-demand and scheduled daily/weekly SLA reports viewable in-app and downloadable as **JSON** or **CSV**.
  - Rotating audit, security, and performance logs (`production_logging.py`).

- **MongoDB Atlas + Automatic Local JSON Fallback**
  - Pooled `MongoClient` (`sitepulse_ai` database) with indexed collections (`users`, `monitors`, `check_history`, `incidents`, `daily_reports`, `weekly_reports`, `actions`, `alerts`, `transactions`, `balance_history`).
  - Automatically falls back to local JSON storage (`users.json`, `monitored_urls.json`, `incidents.json`, `reports.json`) when `MONGODB_URI` is unset or unreachable—ensuring zero startup crashes.

---

## 🏗️ System Architecture

```mermaid
flowchart LR
    Client["SaaS Dashboard & Public Status Page<br/>(HTML5, Chart.js, Socket.IO Client)"]
    Gunicorn["Gunicorn + GeventWebSocketWorker<br/>(gunicorn.conf.py, ProxyFix)"]
    API["Flask REST API & JWT Auth<br/>(backend/app.py)"]
    Loop["Background Monitor Loop<br/>(URL, SSL, System Telemetry, AI Predictor)"]
    Alerts["Alerting & Self-Healing<br/>(Email SMTP, Telegram, Slack/Discord Webhook)"]
    Mongo["MongoDB Atlas<br/>(Pooled Collections & Indexes)"]
    Fallback["Local JSON Fallback<br/>(users, monitors, incidents, reports)"]

    Client <-->|HTTPS + WSS| Gunicorn
    Gunicorn --> API
    API --> Loop
    Loop -->|State Transitions| Alerts
    API <--> Mongo
    Loop <--> Mongo
    API -.->|When MONGODB_URI unset| Fallback
```

---

## 🛠️ Tech Stack

- **Backend:** Python 3.11+, Flask 3, Flask-SocketIO, Flask-JWT-Extended, Flask-CORS, Werkzeug (`ProxyFix`, PBKDF2 password hashing)
- **Production Server:** Gunicorn + Gevent + Gevent-WebSocket (`GeventWebSocketWorker`)
- **Database:** MongoDB Atlas (`pymongo`, `dnspython`, `certifi`) with automatic Local JSON fallback
- **Telemetry & Monitoring:** `psutil`, `requests`, Python `ssl` / `socket`
- **Frontend:** Vanilla JS, CSS Variables (Dark/Light SaaS theme), Chart.js 4, Socket.IO 4

---

## 🚀 Quick Start (Local Development)

### 1. Clone & Install

```bash
git clone https://github.com/siddheshpanditt/SitePulse-AI.git
cd SitePulse-AI
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment (Optional)

```bash
cp .env.example .env
# Edit .env to set JWT_SECRET_KEY, MONGODB_URI, or notification channels
```

> If `MONGODB_URI` is left blank, SitePulse AI runs automatically in **Local Fallback** mode.

### 3. Run Locally

```bash
# Development / standalone gevent server
python3 app.py

# Or production Gunicorn WebSocket server
gunicorn -c gunicorn.conf.py -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 --bind 0.0.0.0:5000 app:app
```

Open **http://localhost:5000** and register an account via **Create Account**.

---

## ☁️ One-Click Deployment (Render / Railway)

The repository includes [render.yaml](render.yaml), [Procfile](Procfile), and [gunicorn.conf.py](gunicorn.conf.py) for zero-config deployment.

1. Click **New + → Blueprint** on [Render](https://dashboard.render.com) and connect `siddheshpanditt/SitePulse-AI`.
2. Configure environment variables:

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `JWT_SECRET_KEY` | Yes (prod) | Auto-generated in `render.yaml` | Secret key for signing JWT access tokens |
| `SECRET_KEY` | Yes (prod) | Auto-generated in `render.yaml` | Flask session/app secret key |
| `MONGODB_URI` | Recommended | *(empty → JSON fallback)* | MongoDB Atlas connection string (`mongodb+srv://...`) |
| `MONGODB_DATABASE` | No | `sitepulse_ai` | MongoDB database name |
| `DEPLOYMENT_URL` | No | `https://google.com` | Primary target URL probed by the health loop |
| `CORS_ORIGINS` | No | `*` | Allowed origins for REST & WebSocket CORS |
| `SMTP_SERVER` / `SMTP_PORT` | No | `smtp.gmail.com` / `587` | SMTP host and TLS port |
| `EMAIL_USER` / `EMAIL_PASSWORD` / `ADMIN_EMAIL` | No | — | Email alert sender, app password, and recipient |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | No | — | Telegram Bot credentials for instant alerts |
| `WEBHOOK_URL` | No | — | Slack, Discord, or custom JSON webhook URL |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | No | — | Optional bootstrap admin user on fresh DB |

> **MongoDB Atlas Note:** Ensure `0.0.0.0/0` (or your host's outbound IPs) is allowed under **Atlas → Security → Network Access**.

---

## 📁 Project Structure & Documentation

See [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md) for the full repository layout and the [`docs/`](docs/README.md) directory for:
- [Installation Guide](docs/installation.md)
- [User Guide](docs/user-guide.md)
- [API Documentation](docs/api-documentation.md)
- [System Architecture](docs/architecture.md)
- [Configuration Reference](docs/configuration.md)
- [Troubleshooting](docs/troubleshooting.md)

---

## 🧪 Running Verification Tests

```bash
python3 test_features.py
```

---

## 📄 License

Licensed under the [MIT License](LICENSE). Created by [Siddhesh Pandit](AUTHOR.md).
