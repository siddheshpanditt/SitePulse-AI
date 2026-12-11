# 👤 User Guide

## Getting Started

### Creating an Account & Signing In
1. Open the app (`http://localhost:5000` locally or your live Render URL).
2. Click **Create Account**, enter a username, work email, and password (minimum 6 characters).
3. Switch to **Sign In** and log into the **SitePulse AI** workspace.

### Workspace Navigation
- **Overview**: KPI summary (Overall Uptime, Monitors Up/Down, Avg Response Time, SSL Expiring Soon, Server Health), live Response Time & Host Telemetry charts, Monitor Status History bars, Recent Incidents, and AI Anomaly Forecast.
- **Monitors**: Add, edit, search, filter (`All` / `Operational` / `Degraded` / `Down` / `Paused`), pause/resume, manually probe (`Check` / `Check All Now`), inspect P50/P95 diagnostics (`Inspect`), and remove monitors.
- **Incidents & Alerts**: Track open/resolved incidents, mark incidents resolved, and review 24h alert suppression stats.
- **AI Insights**: View failure probability forecast, contributing risk factors, self-healing stats, proactive suggestions, and trigger Root Cause Analysis or Proactive/Full Self-Heal.
- **System Telemetry**: Inspect host CPU/RAM/Disk/Network/OS specs, optimize resources, and watch the live WebSocket log stream.
- **Reports**: Generate on-demand daily SLA reports and view or download them as **JSON** or **CSV**.
- **Settings**: Configure and test **Email (SMTP)**, **Telegram Bot**, and **Slack / Discord / Custom Webhooks**, inspect database storage status (`MongoDB Connected` vs `Local Fallback`), and run SSL/DNS/port diagnostics on the primary target.

### Public Status Page
- Visit `/status-page` (also linked as **Status Page ↗** in the dashboard top bar and login footer) to share a read-only, real-time system status page with no login required.
