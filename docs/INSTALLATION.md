# SitePulse AI 2.0 — Installation Guide

## Prerequisites

- **Python:** 3.11+ (tested on Python 3.11 on Render and Python 3.14 locally)
- **Optional Services (all have automatic built-in fallbacks):**
  - **MongoDB Atlas** (`MONGODB_URI`): falls back to local JSON files in `DATA_DIR`
  - **Redis** (`REDIS_URL` / `CELERY_BROKER_URL`): falls back to in-memory sliding-window limiter & gevent tasks
  - **Docker Engine:** falls back gracefully reporting `docker_available: false`
  - **LLM Provider** (`LLM_API_KEY`): falls back to grounded deterministic SRE diagnostics

## Local Setup

```bash
# 1. Clone the repository
git clone https://github.com/siddheshpanditt/SitePulse-AI.git
cd SitePulse-AI

# 2. Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements-dev.txt

# 4. Configure environment variables
cp .env.example .env
# Edit .env and set strong JWT_SECRET_KEY & SECRET_KEY (and optional MONGODB_URI)

# 5. Start the development/local server
python app.py
```

The server binds to `0.0.0.0:5000` by default (configurable via `HOST` and `PORT`).

## Running with Gunicorn + GeventWebSocket (Production Parity)

```bash
gunicorn -c gunicorn.conf.py -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 --bind 0.0.0.0:5000 --timeout 120 app:app
```

## Running Optional Celery Background Worker (When Redis Is Configured)

```bash
export CELERY_BROKER_URL=redis://localhost:6379/0
celery -A worker.celery_app worker --beat --loglevel=info
```

## Running the Automated Test Suite

```bash
pytest -v
```
