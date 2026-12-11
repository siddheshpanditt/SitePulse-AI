"""SLA & Reliability Analytics: Uptime %, Downtime Duration, Error Budget, MTTD, and MTTR."""

from datetime import datetime, timedelta, timezone


SUPPORTED_SLA_TARGETS = [99.0, 99.9, 99.95, 99.99]


def compute_sla_analytics(monitors, incidents, sla_target=99.9, window_days=30):
    """Calculate uptime, downtime minutes, error budget, MTTD, and MTTR from real monitors & incidents."""
    sla_target = float(sla_target or 99.9)
    total_window_minutes = window_days * 24 * 60
    allowed_downtime_minutes = total_window_minutes * (1.0 - sla_target / 100.0)

    uptimes = [float(m.get("uptime_percentage", 100.0)) for m in monitors if not m.get("paused")]
    uptime_pct = round(sum(uptimes) / len(uptimes), 3) if uptimes else 100.0

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=window_days)

    recent_incidents = []
    downtime_minutes = 0.0
    ack_durations_min = []
    resolve_durations_min = []

    for inc in incidents:
        try:
            created = datetime.fromisoformat(inc["created_at"].replace("Z", "+00:00"))
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
        except Exception:
            continue

        if created < cutoff:
            continue
        recent_incidents.append(inc)

        if inc.get("acknowledged_at"):
            try:
                ack_dt = datetime.fromisoformat(inc["acknowledged_at"].replace("Z", "+00:00"))
                if ack_dt.tzinfo is None:
                    ack_dt = ack_dt.replace(tzinfo=timezone.utc)
                ack_durations_min.append(max(0.0, (ack_dt - created).total_seconds() / 60.0))
            except Exception:
                pass

        if inc.get("resolved_at"):
            try:
                res_dt = datetime.fromisoformat(inc["resolved_at"].replace("Z", "+00:00"))
                if res_dt.tzinfo is None:
                    res_dt = res_dt.replace(tzinfo=timezone.utc)
                dur = max(0.0, (res_dt - created).total_seconds() / 60.0)
                downtime_minutes += dur
                resolve_durations_min.append(dur)
            except Exception:
                pass
        else:
            downtime_minutes += max(0.0, (now - created).total_seconds() / 60.0)

    error_budget_remaining_min = round(max(0.0, allowed_downtime_minutes - downtime_minutes), 2)
    error_budget_remaining_pct = round((error_budget_remaining_min / allowed_downtime_minutes) * 100.0, 1) if allowed_downtime_minutes > 0 else 100.0

    # MTTD defaults to probe detection latency (sub-minute) plus average acknowledgement time if recorded
    mttd_minutes = round(sum(ack_durations_min) / len(ack_durations_min), 2) if ack_durations_min else 0.5
    mttr_minutes = round(sum(resolve_durations_min) / len(resolve_durations_min), 2) if resolve_durations_min else 0.0

    return {
        "window_days": window_days,
        "sla_target": sla_target,
        "supported_targets": SUPPORTED_SLA_TARGETS,
        "uptime_percentage": uptime_pct,
        "sla_compliant": uptime_pct >= sla_target,
        "downtime_minutes": round(downtime_minutes, 2),
        "allowed_downtime_minutes": round(allowed_downtime_minutes, 2),
        "error_budget_remaining_minutes": error_budget_remaining_min,
        "error_budget_remaining_pct": error_budget_remaining_pct,
        "incident_frequency": len(recent_incidents),
        "mttd_minutes": mttd_minutes,
        "mttr_minutes": mttr_minutes,
    }
