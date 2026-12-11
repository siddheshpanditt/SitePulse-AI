"""Security & SSRF validation tests."""

import hashlib
import hmac

from security import SlidingWindowRateLimiter, redact_secrets, validate_safe_url, verify_webhook_signature


def test_ssrf_blocks_localhost_private_and_metadata_urls():
    blocked_targets = [
        "http://localhost:5000/admin",
        "http://127.0.0.1:8080/health",
        "http://[::1]:8000/",
        "http://10.0.0.15/internal",
        "http://172.16.5.4/metrics",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "ftp://8.8.8.8/file",
        "http://db.service.local/api",
        "http://vault.internal/v1",
    ]
    for url in blocked_targets:
        ok, err, _ = validate_safe_url(url, resolve_dns=False)
        assert not ok, f"Expected SSRF validator to block {url}"
        assert err


def test_ssrf_allows_public_ip_urls():
    ok, normalized, ips = validate_safe_url("https://8.8.8.8/dns-query", resolve_dns=False)
    assert ok is True
    assert normalized == "https://8.8.8.8/dns-query"
    assert ips == ["8.8.8.8"]


def test_secret_redaction_strips_tokens_and_connection_strings():
    raw = (
        "Failed connecting to mongodb+srv://admin:superSecretPass@cluster0.mongodb.net/db "
        "with Authorization Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig and api_key=sk-1234567890abcdef123456"
    )
    scrubbed = redact_secrets(raw)
    assert "superSecretPass" not in scrubbed
    assert "eyJhbGciOiJIUzI1NiJ9" not in scrubbed
    assert "sk-1234567890abcdef123456" not in scrubbed
    assert "[REDACTED" in scrubbed


def test_webhook_hmac_verification():
    secret = "webhook-secret-key"
    payload = b'{"event":"incident.opened","severity":"critical"}'
    sig = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(payload, f"sha256={sig}", secret) is True
    assert verify_webhook_signature(payload, "sha256=deadbeef", secret) is False


def test_sliding_window_rate_limiter_enforces_limits():
    limiter = SlidingWindowRateLimiter()
    assert limiter.allow("client:test", max_requests=2, window_seconds=60) == (True, 1)
    assert limiter.allow("client:test", max_requests=2, window_seconds=60) == (True, 0)
    allowed, remaining = limiter.allow("client:test", max_requests=2, window_seconds=60)
    assert allowed is False
    assert remaining == 0


def test_http_security_headers_applied(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert "Content-Security-Policy" in res.headers
