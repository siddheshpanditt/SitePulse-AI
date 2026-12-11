# ⚙️ Configuration Guide

## Environment Variables

### Server & Security
```bash
HOST="0.0.0.0"
PORT="5000"
FLASK_DEBUG="false"
CORS_ORIGINS="*"
JWT_SECRET_KEY="your-strong-random-jwt-secret"
SECRET_KEY="your-strong-random-flask-secret"
DEPLOYMENT_URL="https://google.com"
```

### Database (MongoDB Atlas + Automatic Local JSON Fallback)
```bash
MONGODB_URI="mongodb+srv://<username>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority"
MONGODB_DATABASE="sitepulse_ai"
DATA_DIR=""    # Optional directory for local JSON fallback files & logs
```

### Optional — Bootstrap Admin User
```bash
ADMIN_USERNAME=""
ADMIN_PASSWORD=""
```

### Optional — Email (SMTP) Notifications
```bash
SMTP_SERVER="smtp.gmail.com"
SMTP_PORT="587"
EMAIL_USER="your-email@gmail.com"
EMAIL_PASSWORD="your-app-password"
ADMIN_EMAIL="alerts@company.com"
```

### Optional — Telegram Notifications
```bash
TELEGRAM_BOT_TOKEN="your-bot-token"
TELEGRAM_CHAT_ID="your-chat-id"
```

### Optional — Slack / Discord / Custom Webhook Notifications
```bash
WEBHOOK_URL="https://discord.com/api/webhooks/..."
```

### Optional — Financial Monitoring
```bash
SPHERON_API_KEY="your-spheron-api-key"
SPHERON_PROJECT_ID="your-spheron-project-id"
LOW_BALANCE_THRESHOLD="10.0"
```

## Local JSON Fallback Files (Auto-Created When `MONGODB_URI` Is Unset)
- `users.json` — User accounts and PBKDF2 password hashes
- `monitored_urls.json` — Monitored endpoints, recent check history, and SSL metadata
- `incidents.json` — Open and resolved incidents
- `reports.json` — Daily and weekly SLA report snapshots

## Runtime Defaults
- **Telemetry loop interval**: 3 seconds
- **Monitor check interval**: Configurable per monitor (`15s`, `30s`, `60s`, `300s`, `900s`)
- **Daily reports**: Generated at midnight or on-demand via `POST /reports/generate`
- **Weekly reports**: Generated Mondays at 09:00
- **Alert thresholds**: CPU > 80%, Memory > 85%, Disk > 90%, Latency > 5000ms
