# 🔌 API Documentation

## Authentication

### Login
```
POST /auth/login
{
  "username": "your_username",
  "password": "your_password"
}
```

### Signup
```
POST /auth/signup
{
  "username": "newuser",
  "password": "password123",
  "email": "user@example.com"
}
```

## System Monitoring

### Get Real Metrics
```
GET /api/real-metrics
Authorization: Bearer <token>
```

### Get Status
```
GET /status
Authorization: Bearer <token>
```

## AI Features

### Failure Prediction
```
GET /ai/prediction
Authorization: Bearer <token>
```

### Alert Summary
```
GET /ai/alert-summary
Authorization: Bearer <token>
```

### Healing Stats
```
GET /ai/healing-stats
Authorization: Bearer <token>
```

### Trigger Healing
```
POST /ai/proactive-heal
Authorization: Bearer <token>
```

## URL Monitoring

### Add URL
```
POST /monitor-url
Authorization: Bearer <token>
{
  "url": "https://example.com",
  "name": "Example Production",
  "check_interval": 60,
  "expected_status": 200
}
```

### Update Monitor
```
PUT /monitor-url
Authorization: Bearer <token>
{
  "old_url": "https://example.com",
  "new_url": "https://example.com",
  "name": "Example Prod",
  "check_interval": 30,
  "expected_status": 200
}
```

### Pause / Resume Monitor
```
POST /monitor-url/toggle
Authorization: Bearer <token>
{
  "url": "https://example.com"
}
```

### Monitor Diagnostics & Percentiles (P50 / P95)
```
GET /monitor-details?url=https://example.com
Authorization: Bearer <token>
```

### Public Status Page Feed (No Auth Required)
```
GET /api/public-status
```

### Get Monitored URLs
```
GET /monitored-urls
Authorization: Bearer <token>
```

### Check URL
```
POST /check-url
Authorization: Bearer <token>
{
  "url": "https://example.com"
}
```

### Remove URL
```
DELETE /remove-url
Authorization: Bearer <token>
{
  "url": "https://example.com"
}
```

## Self-Healing

### Fix Deployment
```
POST /fix
Authorization: Bearer <token>
```

### Heal URL
```
POST /heal-url
Authorization: Bearer <token>
{
  "url": "https://example.com"
}
```

## Financial

### Get Financial Data
```
GET /financial
Authorization: Bearer <token>
```

## Notifications

### Setup Email
```
POST /setup-email
Authorization: Bearer <token>
{
  "email_user": "user@gmail.com",
  "email_password": "password",
  "admin_email": "admin@company.com"
}
```

### Send Test Notification
```
POST /send-test-notification
Authorization: Bearer <token>
```

### Setup Webhook (Slack / Discord / Generic)
```
POST /setup-webhook
Authorization: Bearer <token>
{
  "webhook_url": "https://discord.com/api/webhooks/..."
}
```

## Incidents & Reports

### Get Incidents
```
GET /incidents
Authorization: Bearer <token>
```

### Resolve Incident
```
POST /incidents/<incident_id>/resolve
Authorization: Bearer <token>
```

### Generate Daily Report
```
POST /reports/generate
Authorization: Bearer <token>
```