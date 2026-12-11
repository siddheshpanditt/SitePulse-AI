"""Security utilities: SSRF validation, DNS rebinding protection, rate limiting, secret redaction, and HTTP headers."""

import hashlib
import hmac
import ipaddress
import logging
import os
import re
import socket
import threading
import time
from collections import defaultdict, deque
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
    "metadata.google.internal",
    "metadata.goog",
    "169.254.169.254",
    "100.100.100.200",
}

SECRET_PATTERNS = [
    (re.compile(r"mongodb(\+srv)?://[^\s\"']+", re.IGNORECASE), "mongodb://[REDACTED]"),
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(api[_-]?key|token|secret|password|passwd|auth)([=:\s\"']+)[A-Za-z0-9\-._~+/=]{6,}", re.IGNORECASE), r"\1\2[REDACTED]"),
    (re.compile(r"sk-[A-Za-z0-9]{16,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"ghp_[A-Za-z0-9]{20,}"), "[REDACTED_GH_TOKEN]"),
]


def is_ip_public_and_safe(ip_str):
    """Return True iff the IP address is globally routable and not private/loopback/metadata/reserved."""
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return False

    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return False

    # Carrier-grade NAT 100.64.0.0/10
    if isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in ipaddress.ip_network("100.64.0.0/10"):
        return False

    return True


def validate_safe_url(raw_url, resolve_dns=True):
    """
    Validate user-supplied monitoring/webhook URLs against SSRF.
    Returns (is_valid: bool, normalized_url_or_error: str, resolved_ips: list[str]).
    """
    if not raw_url or not isinstance(raw_url, str):
        return False, "URL is required", []

    url = raw_url.strip()
    if not url:
        return False, "URL is required", []

    if "://" not in url and ":" not in url.split("/")[0]:
        url = "https://" + url

    try:
        parsed = urlparse(url)
    except Exception:
        return False, "Malformed URL", []

    if parsed.scheme.lower() not in ("http", "https"):
        return False, "Only HTTP and HTTPS schemes are allowed", []

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        return False, "URL must include a valid hostname", []

    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        return False, f"Blocked restricted hostname: {hostname}", []

    # Direct IP literal check
    try:
        ip_literal = ipaddress.ip_address(hostname)
        if not is_ip_public_and_safe(str(ip_literal)):
            return False, f"Blocked private or restricted IP address: {hostname}", []
        return True, url, [str(ip_literal)]
    except ValueError:
        pass

    if not resolve_dns:
        return True, url, []

    # Resolve DNS and verify all returned A/AAAA records are public
    try:
        addr_info = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
        resolved_ips = []
        for entry in addr_info:
            ip_str = entry[4][0]
            if ip_str not in resolved_ips:
                resolved_ips.append(ip_str)
            if not is_ip_public_and_safe(ip_str):
                return False, f"DNS resolved to restricted IP address ({ip_str})", []
        if not resolved_ips:
            return False, "DNS resolution returned no addresses", []
        return True, url, resolved_ips
    except socket.gaierror as e:
        return False, f"DNS resolution failed for {hostname}: {e}", []
    except Exception as e:
        return False, f"URL validation error: {e}", []


def revalidate_dns_before_connect(url):
    """Revalidate resolved IP addresses immediately before performing HTTP connection to mitigate DNS rebinding."""
    ok, result, ips = validate_safe_url(url, resolve_dns=True)
    if not ok:
        raise ValueError(result)
    return result, ips


def redact_secrets(text):
    """Mask sensitive credentials, tokens, and connection strings before logging or LLM transmission."""
    if not text:
        return text
    cleaned = str(text)
    for pattern, replacement in SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def verify_webhook_signature(payload_bytes, signature_header, secret):
    """Verify HMAC-SHA256 webhook signature (supports 'sha256=<hex>' or raw hex)."""
    if not secret or not signature_header:
        return False
    provided = signature_header.strip()
    if provided.startswith("sha256="):
        provided = provided[7:]
    expected = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, provided)


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window rate limiter with optional Redis backend."""

    def __init__(self, redis_client=None):
        self._lock = threading.Lock()
        self._buckets = defaultdict(deque)
        self._redis = redis_client

    def set_redis(self, redis_client):
        self._redis = redis_client

    def allow(self, key, max_requests=60, window_seconds=60):
        now = time.time()
        if self._redis is not None:
            try:
                rkey = f"ratelimit:{key}"
                pipe = self._redis.pipeline()
                pipe.zremrangebyscore(rkey, 0, now - window_seconds)
                pipe.zadd(rkey, {f"{now}": now})
                pipe.zcard(rkey)
                pipe.expire(rkey, window_seconds)
                _, _, count, _ = pipe.execute()
                return count <= max_requests, max(0, max_requests - count)
            except Exception:
                pass

        with self._lock:
            q = self._buckets[key]
            cutoff = now - window_seconds
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_requests:
                return False, 0
            q.append(now)
            return True, max_requests - len(q)


rate_limiter = SlidingWindowRateLimiter()


def apply_security_headers(response):
    """Attach hardened security headers to HTTP responses."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self' https: 'unsafe-inline' 'unsafe-eval'; img-src 'self' data: https:; connect-src 'self' ws: wss: https:;",
    )
    if os.environ.get("ENABLE_HSTS", "false").lower() == "true":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response
