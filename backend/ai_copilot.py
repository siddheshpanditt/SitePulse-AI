"""AI Infrastructure Copilot: context-aware assistant backed by grounded live telemetry tools."""

import json
import logging
import os
from datetime import datetime, timezone

import requests

from security import redact_secrets

logger = logging.getLogger(__name__)


class AIInfrastructureCopilot:
    """Conversational SRE copilot that queries real platform telemetry and never fabricates metrics."""

    def __init__(self):
        self.conversations = {}

    def _build_tool_outputs(self, org_id, context_providers):
        """Execute read-only telemetry tools to gather real workspace facts."""
        monitors = context_providers["get_monitors"](org_id)
        incidents = context_providers["get_incidents"](org_id)
        metrics = context_providers["get_metrics"]()
        prediction = context_providers["get_prediction"]()
        anomaly = context_providers["get_anomaly"](org_id)
        log_groups = context_providers["get_log_groups"](org_id)
        sla = context_providers["get_sla"](org_id)
        deployments = context_providers["get_deployments"](org_id)

        down_monitors = [m for m in monitors if m.get("status") == "down"]
        degraded_monitors = [m for m in monitors if m.get("status") == "degraded"]
        slowest_monitors = sorted(
            [m for m in monitors if m.get("response_time")],
            key=lambda m: float(m.get("response_time", 0)),
            reverse=True,
        )[:5]
        open_incidents = [i for i in incidents if i.get("status") != "resolved"]

        return {
            "monitors_total": len(monitors),
            "monitors_down": [{"name": m.get("name"), "url": m.get("url"), "error": m.get("error"), "status_code": m.get("status_code")} for m in down_monitors],
            "monitors_degraded": [{"name": m.get("name"), "url": m.get("url"), "latency_ms": m.get("response_time"), "status_code": m.get("status_code")} for m in degraded_monitors],
            "slowest_monitors": [{"name": m.get("name"), "latency_ms": m.get("response_time"), "uptime_pct": m.get("uptime_percentage")} for m in slowest_monitors],
            "host_metrics": {
                "cpu_pct": metrics.get("cpu_usage"),
                "memory_pct": metrics.get("memory_usage"),
                "disk_pct": metrics.get("disk_usage"),
                "health_score": metrics.get("deployment_health_score"),
                "primary_latency_ms": metrics.get("latency"),
            },
            "open_incidents": [{"title": i.get("title"), "severity": i.get("severity"), "source": i.get("source"), "message": i.get("message")} for i in open_incidents[:8]],
            "total_incidents": len(incidents),
            "failure_prediction": prediction,
            "anomaly_detection": anomaly.get("current", {}),
            "top_error_groups": [{"service": g.get("service"), "severity": g.get("severity"), "count": g.get("count"), "sample": g.get("sample_message")} for g in log_groups[:5]],
            "sla_summary": sla,
            "recent_deployments": deployments[:3],
        }

    def chat(self, question, org_id, username, context_providers):
        question = redact_secrets((question or "").strip())
        if not question:
            return {"error": "Question is required"}

        facts = self._build_tool_outputs(org_id, context_providers)
        tools_called = ["get_monitors", "get_host_metrics", "get_incidents", "get_ai_prediction", "get_anomaly_score", "get_log_groups", "get_sla_analytics", "get_deployments"]

        llm_key = os.environ.get("LLM_API_KEY", "").strip()
        llm_url = os.environ.get("LLM_API_URL", "https://api.openai.com/v1/chat/completions").strip()
        llm_model = os.environ.get("LLM_MODEL", "gpt-4o-mini").strip()

        answer = None
        provider = "grounded_sre_engine"

        if llm_key:
            try:
                system_prompt = (
                    "You are SitePulse AI Infrastructure Copilot. Answer strictly using the verified JSON tool outputs below. "
                    "Never invent metrics, endpoints, or incidents not present in the tool outputs. Be concise and actionable."
                )
                sanitized_facts = redact_secrets(json.dumps(facts, default=str))
                resp = requests.post(
                    llm_url,
                    headers={"Authorization": f"Bearer {llm_key}", "Content-Type": "application/json"},
                    json={
                        "model": llm_model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": f"Verified telemetry snapshot:\n{sanitized_facts}\n\nQuestion: {question}"},
                        ],
                        "temperature": 0.1,
                        "max_tokens": 500,
                    },
                    timeout=15,
                )
                if resp.status_code == 200:
                    answer = redact_secrets(resp.json()["choices"][0]["message"]["content"])
                    provider = f"llm:{llm_model}"
            except Exception as e:
                logger.warning(f"Copilot LLM call failed, falling back to grounded engine: {e}")

        if answer is None:
            answer = self._deterministic_answer(question, facts)

        conv_key = f"{org_id}:{username}"
        hist = self.conversations.setdefault(conv_key, [])
        entry = {
            "question": question,
            "answer": answer,
            "provider": provider,
            "tools_called": tools_called,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        hist.append(entry)
        self.conversations[conv_key] = hist[-25:]

        return {
            "answer": answer,
            "provider": provider,
            "tools_called": tools_called,
            "facts_summary": {
                "monitors_total": facts["monitors_total"],
                "open_incidents": len(facts["open_incidents"]),
                "health_score": facts["host_metrics"]["health_score"],
                "failure_probability_pct": facts["failure_prediction"].get("failure_probability_pct", 0),
            },
            "timestamp": entry["timestamp"],
        }

    def _deterministic_answer(self, question, facts):
        q = question.lower()
        hm = facts["host_metrics"]
        pred = facts["failure_prediction"]
        anom = facts["anomaly_detection"]

        if any(k in q for k in ("slow", "latency", "performance", "speed")):
            lines = [f"**Latency & Performance Analysis** (Primary probe: `{hm['primary_latency_ms']} ms`, Host CPU: `{hm['cpu_pct']}%`, Memory: `{hm['memory_pct']}%`):"]
            if facts["slowest_monitors"]:
                lines.append("Slowest monitored endpoints:")
                for m in facts["slowest_monitors"][:3]:
                    lines.append(f"- **{m['name']}**: `{m['latency_ms']} ms` (uptime `{m['uptime_pct']}%`)")
            else:
                lines.append("- No monitored endpoints recorded latency samples yet.")
            if facts["recent_deployments"]:
                d = facts["recent_deployments"][0]
                lines.append(f"- Latest deployment: `{d.get('version')}` ({d.get('environment')}, status `{d.get('status')}`)")
            lines.append("**Recommendation:** Inspect P95/P99 latency under **Monitors → Inspect** and check for post-deployment regressions under **Deployments**.")
            return "\n".join(lines)

        if any(k in q for k in ("incident", "down", "fail", "error rate", "outage")):
            lines = [f"**Incident & Failure Summary** (`{len(facts['open_incidents'])}` open incidents, `{len(facts['monitors_down'])}` monitors down):"]
            for inc in facts["open_incidents"][:4]:
                lines.append(f"- **[{inc['severity'].upper()}] {inc['title']}**: {inc['message']}")
            for m in facts["monitors_down"][:3]:
                lines.append(f"- Down endpoint **{m['name']}** (`{m['url']}`): {m.get('error') or 'HTTP ' + str(m.get('status_code'))}")
            if facts["top_error_groups"]:
                lines.append("Top grouped log errors:")
                for g in facts["top_error_groups"][:3]:
                    lines.append(f"- `{g['service']}` ({g['count']}x): {g['sample']}")
            if not facts["open_incidents"] and not facts["monitors_down"] and not facts["top_error_groups"]:
                lines.append("- No active incidents, down monitors, or recurring log errors detected.")
            return "\n".join(lines)

        if any(k in q for k in ("predict", "forecast", "anomaly", "risk")):
            lines = [
                f"**AI Predictive & Anomaly Report**:",
                f"- **Failure Probability:** `{pred.get('failure_probability_pct', 0)}%` ({pred.get('risk_level', 'Healthy')}) | **Statistical Risk Score:** `{pred.get('statistical_risk_score', 0)}/100` | **Confidence:** `{pred.get('confidence_pct', 0)}%`",
                f"- **Isolation Forest Anomaly Engine:** `{anom.get('status')}` — Score `{anom.get('anomaly_score', 0)}/100` ({anom.get('explanation', '')})",
            ]
            if pred.get("factors"):
                lines.append("Contributing factors:")
                for f in pred["factors"]:
                    lines.append(f"- {f}")
            lines.append(f"**Guidance:** {pred.get('recommendation', '')}")
            return "\n".join(lines)

        if any(k in q for k in ("log", "exception", "trace")):
            if not facts["top_error_groups"]:
                return "No warning or error log groups have been captured in the last 24 hours."
            lines = ["**Recent Grouped Log Intelligence:**"]
            for g in facts["top_error_groups"]:
                lines.append(f"- **[{g['severity']}] {g['service']}** (`{g['count']}x`): {g['sample']}")
            return "\n".join(lines)

        # General infrastructure health summary
        sla = facts["sla_summary"]
        return "\n".join([
            f"**SitePulse AI Infrastructure Health Summary**",
            f"- **Health Score:** `{hm['health_score']}/100` | CPU `{hm['cpu_pct']}%` | RAM `{hm['memory_pct']}%` | Disk `{hm['disk_pct']}%`",
            f"- **Monitors:** `{facts['monitors_total']}` total (`{len(facts['monitors_down'])}` down, `{len(facts['monitors_degraded'])}` degraded)",
            f"- **SLA & Reliability:** Uptime `{sla.get('uptime_percentage', 100)}%` (Target `{sla.get('sla_target', 99.9)}%`), MTTR `{sla.get('mttr_minutes', 0)}m`, Open Incidents `{len(facts['open_incidents'])}`",
            f"- **AI Forecast:** `{pred.get('failure_probability_pct', 0)}%` failure risk (`{pred.get('risk_level', 'Healthy')}`)",
        ])


ai_copilot = AIInfrastructureCopilot()
