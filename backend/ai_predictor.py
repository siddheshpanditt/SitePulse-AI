"""AI Failure Prediction Engine: sliding-window trend analysis with separated risk score & calibrated probability."""

import logging
import math
from collections import deque
from datetime import datetime, timezone

try:
    import numpy as np
except ImportError:
    class NumpyFallback:
        @staticmethod
        def polyfit(x, y, deg):
            if len(x) < 2:
                return [0.0, 0.0]
            n = len(x)
            sx, sy = sum(x), sum(y)
            sxy = sum(x[i] * y[i] for i in range(n))
            sx2 = sum(x[i] * x[i] for i in range(n))
            denom = n * sx2 - sx * sx
            return [(n * sxy - sx * sy) / denom if denom != 0 else 0.0, 0.0]

        @staticmethod
        def mean(arr):
            return sum(arr) / len(arr) if arr else 0.0

    np = NumpyFallback()

logger = logging.getLogger(__name__)


class AIPredictor:
    """Sliding-window predictive failure engine distinguishing statistical risk scores from calibrated probabilities."""

    def __init__(self):
        self.cpu_history = deque(maxlen=150)
        self.memory_history = deque(maxlen=150)
        self.latency_history = deque(maxlen=150)
        self.failure_patterns = []

    def add_metrics(self, cpu, memory, latency, is_online):
        timestamp = datetime.now(timezone.utc)
        self.cpu_history.append({"value": float(cpu or 0.0), "timestamp": timestamp, "online": bool(is_online)})
        self.memory_history.append({"value": float(memory or 0.0), "timestamp": timestamp, "online": bool(is_online)})
        self.latency_history.append({"value": float(latency or 0.0), "timestamp": timestamp, "online": bool(is_online)})

    def _calibrate_probability(self, statistical_risk_score, recent_failure_rate):
        """
        Convert raw statistical risk score (0..100) into a calibrated failure probability (0.0..0.98)
        using logistic calibration anchored by observed failure rate.
        """
        logit = -3.2 + 0.055 * statistical_risk_score + 2.1 * recent_failure_rate
        prob = 1.0 / (1.0 + math.exp(-logit))
        return round(min(0.98, max(0.01, prob)), 3)

    def predict_failure_probability(self):
        sample_count = len(self.cpu_history)
        if sample_count < 10:
            return {
                "status": "insufficient_data",
                "samples_collected": sample_count,
                "samples_required": 10,
                "statistical_risk_score": 0,
                "probability": 0.0,
                "failure_probability_pct": 0,
                "risk_level": "Collecting Baseline",
                "confidence": "low",
                "confidence_pct": round((sample_count / 10.0) * 35),
                "factors": [],
                "recommendation": f"Collecting sliding-window telemetry ({sample_count}/10 samples).",
                "risk_timeline": [],
            }

        risk_factors = []
        stat_score = 0.0

        recent_cpu = [m["value"] for m in list(self.cpu_history)[-15:]]
        cpu_trend = float(np.polyfit(list(range(len(recent_cpu))), recent_cpu, 1)[0])
        if cpu_trend > 1.5:
            stat_score += 22.0
            risk_factors.append(f"Increasing CPU trend (+{cpu_trend:.1f}%/sample)")
        if recent_cpu[-1] > 85:
            stat_score += 28.0
            risk_factors.append(f"Abnormal CPU consumption ({recent_cpu[-1]:.1f}%)")
        elif recent_cpu[-1] > 70:
            stat_score += 12.0
            risk_factors.append(f"Elevated CPU consumption ({recent_cpu[-1]:.1f}%)")

        recent_memory = [m["value"] for m in list(self.memory_history)[-15:]]
        mem_trend = float(np.polyfit(list(range(len(recent_memory))), recent_memory, 1)[0])
        if mem_trend > 0.8:
            stat_score += 18.0
            risk_factors.append(f"Increasing memory usage (+{mem_trend:.1f}%/sample)")
        if recent_memory[-1] > 90:
            stat_score += 35.0
            risk_factors.append(f"Critical memory pressure ({recent_memory[-1]:.1f}%)")
        elif recent_memory[-1] > 80:
            stat_score += 16.0
            risk_factors.append(f"High memory utilization ({recent_memory[-1]:.1f}%)")

        recent_latency = [m["value"] for m in list(self.latency_history)[-10:]]
        avg_latency = float(np.mean(recent_latency)) if recent_latency else 0.0
        if avg_latency > 3000:
            stat_score += 26.0
            risk_factors.append(f"High API latency ({avg_latency:.0f}ms avg)")
        elif avg_latency > 1500:
            stat_score += 12.0
            risk_factors.append(f"Elevated API latency ({avg_latency:.0f}ms avg)")

        window_20 = list(self.cpu_history)[-20:]
        failures = sum(1 for m in window_20 if not m["online"])
        failure_rate = failures / len(window_20)
        if failures > 0:
            stat_score += min(30.0, failures * 10.0)
            risk_factors.append(f"Recent probe instability ({failures}/{len(window_20)} failed checks)")

        stat_score = round(min(100.0, stat_score), 1)
        calibrated_prob = self._calibrate_probability(stat_score, failure_rate)
        prob_pct = int(round(calibrated_prob * 100))

        if prob_pct >= 75 or stat_score >= 75:
            risk_level = "Critical"
        elif prob_pct >= 45 or stat_score >= 50:
            risk_level = "High"
        elif prob_pct >= 20 or stat_score >= 25:
            risk_level = "Elevated"
        else:
            risk_level = "Healthy"

        confidence_pct = min(98, int(45 + (sample_count / 100.0) * 53))
        confidence_label = "high" if confidence_pct >= 80 else "medium" if confidence_pct >= 60 else "low"

        # Horizon risk timeline (+5m, +15m, +30m, +60m)
        slope_boost = max(0.0, cpu_trend * 0.8 + mem_trend * 1.2)
        risk_timeline = [
            {"horizon": "Now", "probability_pct": prob_pct, "statistical_risk": stat_score},
            {"horizon": "+15m", "probability_pct": min(98, int(round(prob_pct + slope_boost * 2))), "statistical_risk": round(min(100.0, stat_score + slope_boost * 2), 1)},
            {"horizon": "+30m", "probability_pct": min(98, int(round(prob_pct + slope_boost * 4))), "statistical_risk": round(min(100.0, stat_score + slope_boost * 4), 1)},
            {"horizon": "+60m", "probability_pct": min(98, int(round(prob_pct + slope_boost * 6))), "statistical_risk": round(min(100.0, stat_score + slope_boost * 6), 1)},
        ]

        return {
            "status": "active",
            "samples_collected": sample_count,
            "samples_required": 10,
            "statistical_risk_score": stat_score,
            "probability": calibrated_prob,
            "failure_probability_pct": prob_pct,
            "risk_level": risk_level,
            "confidence": confidence_label,
            "confidence_pct": confidence_pct,
            "factors": risk_factors,
            "recommendation": self._get_recommendation(calibrated_prob, risk_factors),
            "risk_timeline": risk_timeline,
        }

    def _get_recommendation(self, probability, factors):
        if probability >= 0.75:
            return "CRITICAL: Immediate remediation recommended. Review memory/CPU consumers or approve self-healing."
        if probability >= 0.45:
            return "WARNING: Elevated failure risk detected. Monitor latency and prepare scale/restart actions."
        if probability >= 0.20:
            return "CAUTION: Minor stress indicators observed in recent telemetry window."
        return "HEALTHY: System operating within normal statistical baselines."

    def analyze_root_cause(self, failure_data):
        causes = []
        pre_failure_window = failure_data.get("pre_failure_metrics", [])
        if not pre_failure_window:
            return {
                "primary_cause": "Unknown",
                "contributing_factors": [],
                "confidence": 0.2,
                "recommended_actions": ["Collect more telemetry before diagnosing."],
            }

        high_cpu = any(m.get("cpu", 0) > 90 for m in pre_failure_window[-5:])
        high_memory = any(m.get("memory", 0) > 95 for m in pre_failure_window[-5:])
        high_latency = any(m.get("latency", 0) > 5000 for m in pre_failure_window[-3:])

        if high_memory:
            causes.append({"cause": "Memory Exhaustion", "confidence": 0.9, "evidence": "Memory usage >95%"})
        if high_cpu:
            causes.append({"cause": "CPU Overload", "confidence": 0.82, "evidence": "CPU usage >90%"})
        if high_latency:
            causes.append({"cause": "Network Latency Spike", "confidence": 0.75, "evidence": "Latency >5000ms"})

        similar = self._find_similar_patterns(failure_data)
        causes.extend(similar)

        if not causes:
            causes.append({
                "cause": "External Dependency or Upstream Timeout",
                "confidence": 0.6,
                "evidence": "Internal host CPU/RAM within normal thresholds",
            })

        primary = max(causes, key=lambda c: c["confidence"])
        return {
            "primary_cause": primary["cause"],
            "contributing_factors": [c for c in causes if c != primary],
            "confidence": primary["confidence"],
            "recommended_actions": self._get_recovery_actions(primary["cause"]),
        }

    def _find_similar_patterns(self, current_failure):
        patterns = []
        for pattern in self.failure_patterns:
            sim = self._calculate_pattern_similarity(current_failure, pattern)
            if sim > 0.7:
                patterns.append({
                    "cause": pattern.get("resolved_cause", "Recurring Historical Pattern"),
                    "confidence": round(sim * 0.8, 2),
                    "evidence": f"Similar to incident on {pattern.get('date', 'previous run')}",
                })
        return patterns

    def _calculate_pattern_similarity(self, failure1, failure2):
        score, factors = 0.0, 0
        for metric in ("cpu", "memory", "latency"):
            if metric in failure1 and metric in failure2:
                max_val = max(failure1[metric], failure2[metric])
                if max_val > 0:
                    score += 1.0 - (abs(failure1[metric] - failure2[metric]) / max_val)
                    factors += 1
        return score / factors if factors > 0 else 0.0

    def _get_recovery_actions(self, cause):
        actions = {
            "Memory Exhaustion": [
                "Clear safe application caches",
                "Trigger worker garbage collection",
                "Restart high-memory worker processes",
            ],
            "CPU Overload": [
                "Inspect hot endpoints and database queries",
                "Throttle non-critical background jobs",
                "Scale worker concurrency",
            ],
            "Network Latency Spike": [
                "Check DNS resolution and upstream TLS handshakes",
                "Verify regional probe connectivity",
                "Retry degraded services",
            ],
        }
        return actions.get(cause, ["Run endpoint health checks", "Inspect Logs Explorer for grouped exceptions"])

    def record_failure_pattern(self, failure_data, resolution):
        pattern = {
            "date": datetime.now(timezone.utc).isoformat(),
            "failure_data": failure_data,
            "resolved_cause": resolution.get("cause"),
            "resolution_time": resolution.get("time_to_resolve"),
            "actions_taken": resolution.get("actions"),
        }
        self.failure_patterns.append(pattern)
        if len(self.failure_patterns) > 50:
            self.failure_patterns.pop(0)


ai_predictor = AIPredictor()
