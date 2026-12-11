"""Modular OpenTelemetry integration: distributed tracing, latency/error metrics & service dependency map."""

import logging
import threading
from collections import Counter, defaultdict, deque
from datetime import datetime, timezone

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult

logger = logging.getLogger(__name__)


class InMemoryObservabilityExporter(SpanExporter):
    """Exports OpenTelemetry spans into an in-memory ring buffer for live topology & trace views."""

    def __init__(self, store_ref):
        self.store = store_ref

    def export(self, spans):
        for span in spans:
            attrs = dict(span.attributes or {})
            duration_ms = round(((span.end_time or 0) - (span.start_time or 0)) / 1_000_000.0, 2)
            status_code = span.status.status_code.name if span.status else "UNSET"
            is_error = status_code == "ERROR" or int(attrs.get("http.status_code", 200)) >= 500
            entry = {
                "trace_id": format(span.context.trace_id, "032x"),
                "span_id": format(span.context.span_id, "016x"),
                "name": span.name,
                "service": attrs.get("service.name", "sitepulse-api"),
                "downstream": attrs.get("peer.service"),
                "http_method": attrs.get("http.method"),
                "http_route": attrs.get("http.route"),
                "http_status": attrs.get("http.status_code"),
                "duration_ms": duration_ms,
                "error": is_error,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self.store.record_span(entry)
        return SpanExportResult.SUCCESS

    def shutdown(self):
        pass


class OpenTelemetryService:
    """Provides OpenTelemetry tracer, dependency graph extraction, and per-service trace analytics."""

    def __init__(self):
        self._lock = threading.Lock()
        self.spans = deque(maxlen=500)
        self.dependencies = defaultdict(lambda: {"calls": 0, "errors": 0, "total_ms": 0.0})

        resource = Resource.create({"service.name": "sitepulse-api", "service.version": "2.0.0"})
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(SimpleSpanProcessor(InMemoryObservabilityExporter(self)))
        trace.set_tracer_provider(provider)
        self.tracer = trace.get_tracer("sitepulse.ai", "2.0.0")

    def record_span(self, entry):
        with self._lock:
            self.spans.appendleft(entry)
            src = entry.get("service", "sitepulse-api")
            dst = entry.get("downstream")
            if dst:
                edge = self.dependencies[(src, dst)]
                edge["calls"] += 1
                edge["total_ms"] += float(entry.get("duration_ms", 0))
                if entry.get("error"):
                    edge["errors"] += 1

    def record_dependency_call(self, source_service, target_service, duration_ms, error=False):
        with self.tracer.start_as_current_span(f"{source_service} -> {target_service}") as span:
            span.set_attribute("service.name", source_service)
            span.set_attribute("peer.service", target_service)
            span.set_attribute("http.status_code", 500 if error else 200)
            if error:
                span.set_status(trace.Status(trace.StatusCode.ERROR))

    def get_overview(self):
        with self._lock:
            spans = list(self.spans)
            deps = dict(self.dependencies)

        service_stats = defaultdict(lambda: {"calls": 0, "errors": 0, "total_ms": 0.0})
        for s in spans:
            svc = s.get("service", "sitepulse-api")
            service_stats[svc]["calls"] += 1
            service_stats[svc]["total_ms"] += float(s.get("duration_ms", 0))
            if s.get("error"):
                service_stats[svc]["errors"] += 1

        nodes = []
        all_names = set(service_stats.keys())
        for src, dst in deps.keys():
            all_names.add(src)
            all_names.add(dst)

        for name in sorted(all_names):
            st = service_stats.get(name, {"calls": 0, "errors": 0, "total_ms": 0.0})
            calls = st["calls"]
            err_rate = round((st["errors"] / calls) * 100, 2) if calls else 0.0
            avg_ms = round(st["total_ms"] / calls, 2) if calls else 0.0
            nodes.append({
                "id": name,
                "calls": calls,
                "errors": st["errors"],
                "error_rate_pct": err_rate,
                "avg_latency_ms": avg_ms,
                "health": "degraded" if err_rate >= 5.0 else "healthy",
            })

        edges = []
        for (src, dst), st in deps.items():
            calls = st["calls"]
            err_rate = round((st["errors"] / calls) * 100, 2) if calls else 0.0
            edges.append({
                "source": src,
                "target": dst,
                "calls": calls,
                "errors": st["errors"],
                "error_rate_pct": err_rate,
                "avg_latency_ms": round(st["total_ms"] / calls, 2) if calls else 0.0,
            })

        return {
            "nodes": nodes,
            "edges": edges,
            "recent_traces": spans[:40],
            "total_spans": len(spans),
        }


otel_service = OpenTelemetryService()
