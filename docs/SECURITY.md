# SitePulse AI 2.0 — Security Architecture

## 1. Server-Side Request Forgery (SSRF) & DNS Rebinding Protection (`backend/security.py`)

Every user-controlled URL submitted to `/monitor-url`, `/api/v2/api-tests`, `/api/v2/distributed/probe`, or redirect follow-ups enforces multi-stage SSRF checks:
- **Scheme Allowlist:** Only `http://` and `https://` are permitted (`ftp://`, `file://`, `gopher://`, etc. are rejected).
- **Blocked Hostnames:** Rejects `localhost`, `localhost.localdomain`, `ip6-localhost`, `metadata.google.internal`, `metadata.goog`, `*.local`, `*.internal`.
- **Restricted IP Ranges:** Blocks private (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), loopback (`127.0.0.0/8`, `::1`), link-local / cloud metadata (`169.254.0.0/16`, `169.254.169.254`), multicast, reserved, unspecified, and Carrier-Grade NAT (`100.64.0.0/10`).
- **Pre-Connection DNS Revalidation (`revalidate_dns_before_connect`):** Re-resolves A/AAAA records right before opening the socket/HTTP connection and validates every redirect hop manually with `allow_redirects=False` so DNS rebinding or 302 redirects to internal metadata IPs are blocked.

## 2. Multi-Tenant Isolation & RBAC (`backend/tenant_manager.py`, `backend/api_v2.py`)

- Every tenant collection carries `org_id` scoping (`organizations`, `api_tests`, `deployments`, `app_logs`, `healing_audit`, `distributed_agents`, `incidents`, `monitored_urls`).
- Passing a foreign `X-Organization-Id` returns **HTTP 403 Forbidden**.
- Role permissions follow strict hierarchy: `viewer (1) < developer (2) < admin (3) < owner (4)`.
- Scoped API keys are stored exclusively as SHA-256 digests (`key_hash`); plaintext keys (`sp_live_...`) are shown only once at creation.

## 3. Autonomous Self-Healing Safety (`backend/enhanced_self_healing.py`)

- **No Arbitrary Shell Execution:** Shell commands from LLMs or users are never executed (`os.system` removed).
- **Strict Action Allowlist:** Only predefined playbooks in `ALLOWLISTED_ACTIONS` can execute (`clear_safe_caches`, `trigger_health_checks`, `retry_failed_services`, `restart_unhealthy_container`, `restart_application_worker`, `run_predefined_recovery_script`).
- **Human Approval Gate:** Destructive actions (container/worker restarts, recovery scripts) enter `pending_approval` and require explicit `admin+` approval before running.
- **Cooldowns & Emergency Kill Switch:** Per-org action cooldowns prevent restart loops, and `POST /api/v2/healing/kill-switch` immediately aborts or blocks all automated recovery.

## 4. Credential & LLM Data Protection

- `redact_secrets()` scrubs MongoDB URIs (`mongodb+srv://...`), `Bearer` tokens, API keys (`sk-...`, `ghp_...`), and password assignments before writing logs or sending telemetry context to external LLM APIs.
- Docker daemon socket access is never exposed over public routes; `ALLOW_DOCKER_CONTROL` defaults to `false`.

## 5. Transport, Headers & Rate Limiting

- Hardened HTTP response headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy`, optional `HSTS`).
- HMAC-SHA256 webhook signature verification helper (`verify_webhook_signature`) and sliding-window rate limiting on auth and AI endpoints.
