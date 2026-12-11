# 📁 Project Structure

```
SitePulse-AI/
├── app.py                     # Root production entrypoint (exposes Flask & SocketIO app)
├── gunicorn.conf.py           # Gunicorn gevent monkey-patch & post_worker_init lifecycle
├── backend/                   # Backend application
│   ├── app.py                 # Main Flask + SocketIO application & REST API
│   ├── ai_predictor.py        # AI failure prediction & root cause analysis
│   ├── intelligent_alerting.py # Alert deduplication & storm suppression
│   ├── enhanced_self_healing.py # Autonomous self-healing strategies
│   ├── production_logging.py   # Rotating audit, security & performance logs
│   ├── url_monitor.py         # URL, SSL expiry, pause/resume & P50/P95 monitor engine
│   ├── incident_store.py      # Incident timeline & report persistence (MongoDB + JSON)
│   ├── advanced_monitor.py    # SSL, DNS, port & header diagnostics
│   ├── notification_service.py # Email (SMTP), Telegram & Slack/Discord Webhook alerts
│   ├── deposit_monitor.py     # Financial / balance monitoring
│   ├── mongodb_client.py      # Pooled MongoDB Atlas client
│   ├── local_auth.py          # Password hashing & user auth (MongoDB + JSON fallback)
│   ├── deployment_client.py   # Deployment restart integration
│   ├── websocket_handlers.py  # Real-time Socket.IO event handlers
│   └── requirements.txt       # Backend Python dependencies
├── frontend/                  # Frontend application
│   ├── auth.html              # Split-screen SaaS login & signup page
│   ├── dynamic_dashboard.html # Full observability SaaS dashboard
│   └── status_page.html       # Public-facing system status page (/status-page)
├── templates/                 # Legacy HTML templates
│   └── index.html             # Simple status dashboard
├── static/                    # Static assets
│   └── styles.css             # Dashboard stylesheet
├── docs/                      # Complete documentation
│   ├── README.md              # Documentation index
│   ├── installation.md        # Setup guide
│   ├── user-guide.md          # User manual
│   ├── api-documentation.md   # API reference
│   ├── architecture.md        # System design
│   ├── configuration.md       # Settings guide
│   ├── troubleshooting.md     # Problem solving
│   ├── contributing.md        # Contribution guide
│   └── changelog.md           # Version history
├── daily_report.py            # Scheduled daily email report script
├── test_features.py           # Feature testing
├── requirements.txt           # Root Python dependencies (for Render/Railway)
├── render.yaml                # Render one-click deployment blueprint
├── Procfile                   # Production process definition (Gunicorn + WebSockets)
├── .env.example               # Environment variables template
├── README.md                  # Main project README
├── LICENSE                    # MIT License
├── AUTHOR.md                  # Author information
├── .gitignore                 # Git ignore rules
├── QUICK_START.md             # Quick start guide
└── RUN_COMMANDS.md            # Run commands reference
```

## 🎯 Essential Files Only

This structure contains only the essential files needed for:
- ✅ Running the application
- ✅ Complete functionality
- ✅ Professional documentation
- ✅ Easy deployment
- ✅ GitHub distribution