# SitePulse AI 2.0 — API Documentation

All `/api/v2/*` endpoints accept either:
- `Authorization: Bearer <access_token>` (with optional `X-Organization-Id: <org_id>`)
- `X-API-Key: sp_live_<token>`

Cross-organization access attempts by non-members return **HTTP 403 Forbidden**.

---

## Authentication (`/auth/*`)

| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/auth/signup` | Register user `{username, email, password}` & create default organization |
| `POST` | `/auth/login` | Authenticate `{username, password}` → returns `access_token`, `refresh_token`, `active_org`, `organizations` |
| `POST` | `/auth/refresh` | Exchange `refresh_token` in `Authorization: Bearer` header for a fresh `access_token` |

---

## Organizations, RBAC, API Keys & Billing (`/api/v2/orgs*`)

| Method | Endpoint | Min Role | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v2/orgs` | `viewer` | Active org, user role, organizations list, current plan & quota usage |
| `POST` | `/api/v2/orgs` | `viewer` | Create new organization `{name, plan}` |
| `POST` | `/api/v2/orgs/projects` | `developer` | Create project inside active org `{name, environment}` |
| `POST` | `/api/v2/orgs/invite` | `admin` | Invite user by email `{email, role}` → returns invite token |
| `POST` | `/api/v2/orgs/accept-invite` | `viewer` | Accept workspace invite `{token}` |
| `PUT` | `/api/v2/orgs/members/<username>/role` | `admin` | Update member RBAC role `{role}` (`owner\|admin\|developer\|viewer`) |
| `GET` | `/api/v2/orgs/api-keys` | `developer` | List org API keys (masked prefixes) |
| `POST` | `/api/v2/orgs/api-keys` | `admin` | Generate SHA-256 hashed scoped API key `{name, scopes}` |
| `DELETE` | `/api/v2/orgs/api-keys/<key_id>` | `admin` | Revoke API key |
| `POST` | `/api/v2/orgs/plan` | `admin` | Update subscription plan `{plan, sla_target}` |
| `GET` | `/api/v2/orgs/audit-logs` | `admin` | Retrieve tenant security audit logs |

---

## Monitors & Diagnostics

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/monitored-urls` | List tenant-scoped monitors with SSL & uptime |
| `POST` | `/monitor-url` | Add HTTP/HTTPS monitor `{url, name, check_interval, expected_status}` (SSRF-validated + quota-checked) |
| `PUT` | `/monitor-url` | Update monitor (`old_url`, `new_url`, `name`, `check_interval`, `expected_status`, `maintenance_mode`) |
| `POST` | `/monitor-url/toggle` | Pause/resume monitor `{url}` |
| `POST` | `/check-url` | Run immediate probe `{url}` |
| `POST` | `/check-all-urls` | Check all tenant monitors |
| `POST` | `/remove-url` | Delete monitor `{url}` |
| `GET` | `/monitor-details?url=...` | Deep DNS/SSL/Port diagnostics & P50/P95/P99 latency percentiles |
| `GET` | `/api/public-status?org=<slug>` | Public sanitized status page payload |

---

## API Testing Engine (`/api/v2/api-tests*`)

| Method | Endpoint | Min Role | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v2/api-tests` | `viewer` | List saved API tests |
| `POST` | `/api/v2/api-tests` | `developer` | Create & run scheduled API test (`method`, `url`, `headers`, `query_params`, `body`, `auth_type`, `auth_token`, `expected_status`, `expected_json_key`, `expected_text`) |
| `POST` | `/api/v2/api-tests/execute` | `developer` | Execute one-off ad-hoc API test without saving |
| `POST` | `/api/v2/api-tests/<test_id>/run` | `developer` | Run a saved API test immediately |
| `DELETE` | `/api/v2/api-tests/<test_id>` | `developer` | Delete a saved API test |

---

## AI Insights, Logs Explorer & Copilot

| Method | Endpoint | Min Role | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v2/ai/anomalies` | `viewer` | Latest Isolation Forest anomaly score, severity, affected metrics & history |
| `GET` | `/ai/prediction` | `viewer` | Statistical risk score, calibrated failure probability, factors & timeline |
| `POST` | `/ai/root-cause` | `viewer` | Automated root-cause evaluation |
| `GET` | `/api/v2/logs` | `viewer` | Query logs (`search`, `severity`, `service`, `source`, `hours`) |
| `POST` | `/api/v2/logs` | `developer` | Ingest & classify log `{message, service, source, severity, stack_trace}` |
| `GET` | `/api/v2/logs/groups` | `viewer` | Error clusters & hourly frequency series |
| `POST` | `/api/v2/logs/groups/<group_id>/explain` | `viewer` | Root-cause explanation for grouped error signature |
| `POST` | `/api/v2/copilot/chat` | `viewer` | Query grounded AI Infrastructure Copilot `{question}` |

---

## Autonomous Self-Healing (`/api/v2/healing/*`)

| Method | Endpoint | Min Role | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v2/healing/overview` | `viewer` | Kill switch state, allowlisted actions & audited 10-step workflow history |
| `POST` | `/api/v2/healing/trigger` | `developer` | Propose or run allowlisted recovery `{issue_type, action_name, require_approval}` |
| `POST` | `/api/v2/healing/workflows/<wf_id>/approve` | `admin` | Approve & execute a `pending_approval` workflow |
| `POST` | `/api/v2/healing/workflows/<wf_id>/reject` | `admin` | Reject a pending healing workflow |
| `POST` | `/api/v2/healing/kill-switch` | `admin` | Toggle global self-healing emergency kill switch `{enabled}` |

---

## Docker, Distributed, OpenTelemetry, SLA, Incidents & Deployments

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/v2/docker/containers` | Docker daemon availability & live container telemetry |
| `GET` | `/api/v2/docker/containers/<id>/logs` | Read tail logs for container (`developer+`) |
| `POST` | `/api/v2/docker/containers/<id>/restart` | Queue approval-gated container restart (`admin+`) |
| `GET` | `/api/v2/distributed/overview` | Regional latency/availability summary (`india`, `usa`, `europe`, `singapore`) |
| `POST` | `/api/v2/distributed/probe` | Execute central regional probe `{url, region}` (SSRF-checked) |
| `POST` | `/api/v2/distributed/ingest` | Ingest probe payload from remote regional agent |
| `GET` | `/api/v2/otel/overview` | Service dependency nodes, edges, error rates & recent traces |
| `POST` | `/api/v2/otel/test-trace` | Emit sample dependency spans for trace verification |
| `GET` | `/api/v2/sla/analytics?days=30` | Uptime %, error budget remaining, incident frequency, MTTD, MTTR |
| `GET/POST` | `/api/v2/deployments` | List or record deployments `{version, environment, service, notes}` |
| `POST` | `/api/v2/deployments/<id>/rollback` | Mark deployment rolled back (`admin+`) |
| `POST` | `/api/v2/incidents/<id>/{ack,assign,comments,postmortem}` | Incident workflow actions & postmortem generation |
| `GET/POST/DELETE` | `/api/v2/notification-rules` | Manage per-tenant severity notification rules |
| `GET` | `/api/v2/system/architecture-status` | Live storage, Celery/Redis queue, Docker SDK, LLM & OTel readiness |
