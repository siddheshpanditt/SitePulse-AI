# 📁 Project Structure

```
SitePulse-AI/
├── app.py                     # Root production entrypoint (exposes Flask & SocketIO app)
├── backend/                   # Backend application
│   ├── app.py                 # Main Flask + SocketIO application
│   ├── ai_predictor.py        # AI failure prediction
│   ├── intelligent_alerting.py # Smart alert system
│   ├── enhanced_self_healing.py # Self-healing mechanisms
│   ├── production_logging.py   # Enterprise logging
│   ├── url_monitor.py         # Website monitoring
│   ├── advanced_monitor.py    # SSL/DNS monitoring
│   ├── notification_service.py # Email/Telegram alerts
│   ├── deposit_monitor.py     # Financial tracking
│   ├── mongodb_client.py      # Database client
│   ├── local_auth.py          # Authentication system
│   ├── deployment_client.py   # Deployment management
│   ├── websocket_handlers.py  # Real-time updates
│   └── requirements.txt       # Backend Python dependencies
├── frontend/                  # Frontend application
│   ├── auth.html              # Login/Signup page
│   └── dynamic_dashboard.html # Main dashboard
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