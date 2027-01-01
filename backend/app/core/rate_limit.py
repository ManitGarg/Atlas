"""Rate limiting supporting in-memory (single-process dev) and Upstash Redis (serverless/prod).

- InMemoryRateLimiter is used when RATE_LIMIT_BACKEND="memory" (default).
- UpstashRateLimiter is used when RATE_LIMIT_BACKEND="upstash" via Upstash REST API.
- Client-supplied X-Forwarded-For is NEVER trusted unless TRUSTED_PROXY_HEADERS=true.
"""
import ipaddress
import logging
import math
import threading
import time
from collections import deque

import httpx
from fastapi import HTTPException, Request, status

from app.core.config import settings

logger = logging.getLogger("atlas.rate_limit")


class InMemoryRateLimiter:
    """Thread-safe sliding-window counter keyed by arbitrary strings."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, key: str, limit: int, window_seconds: int) -> int | None:
        """Record an attempt and return Retry-After seconds if limit is exceeded."""
        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket

            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(window_seconds - (now - bucket[0])))
                return retry_after

            bucket.append(now)
            return None

    def reset(self) -> None:
        """Clear all recorded rate-limit buckets (used by tests)."""
        with self._lock:
            self._buckets.clear()


class UpstashRateLimiter:
    """Shared fixed-window rate limiter backed by Upstash Redis REST API."""

    def __init__(
        self,
        rest_url: str | None = None,
        rest_token: str | None = None,
        timeout_seconds: float | None = None,
        fail_open: bool | None = None,
    ) -> None:
        self._rest_url = (rest_url or settings.UPSTASH_REDIS_REST_URL or "").rstrip("/")
        if rest_token is not None:
            self._rest_token = rest_token
        elif settings.UPSTASH_REDIS_REST_TOKEN is not None:
            self._rest_token = settings.UPSTASH_REDIS_REST_TOKEN.get_secret_value()
        else:
            self._rest_token = ""
        self._timeout = (
            timeout_seconds if timeout_seconds is not None else settings.RATE_LIMIT_TIMEOUT_SECONDS
        )
        self._fail_open = fail_open if fail_open is not None else settings.RATE_LIMIT_FAIL_OPEN

    def _handle_backend_failure(self) -> int | None:
        logger.warning("upstash_rate_limit_unavailable")
        if self._fail_open:
            return None
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication rate-limit service is temporarily unavailable.",
        )

    def check(self, key: str, limit: int, window_seconds: int) -> int | None:
        """Atomically increment counter via Upstash REST pipeline and return Retry-After if exceeded."""
        namespaced_key = f"atlas:rl:{key}"
        headers = {"Authorization": f"Bearer {self._rest_token}"}
        pipeline_url = f"{self._rest_url}/pipeline"
        commands = [
            ["INCR", namespaced_key],
            ["TTL", namespaced_key],
        ]

        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(pipeline_url, headers=headers, json=commands)
                if resp.status_code != 200:
                    return self._handle_backend_failure()
                results = resp.json()
                count = int(results[0]["result"])
                ttl = int(results[1]["result"])
                if ttl < 0:
                    exp_resp = client.post(
                        pipeline_url,
                        headers=headers,
                        json=[["EXPIRE", namespaced_key, window_seconds]],
                    )
                    if exp_resp.status_code != 200:
                        return self._handle_backend_failure()
                    ttl = window_seconds
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
            return self._handle_backend_failure()

        if count > limit:
            return max(1, ttl if ttl > 0 else window_seconds)
        return None


rate_limiter = InMemoryRateLimiter()


def _get_active_limiter():
    if settings.RATE_LIMIT_BACKEND == "upstash":
        return UpstashRateLimiter()
    return rate_limiter


def _parse_valid_ip(candidate: str) -> str | None:
    stripped = candidate.strip()
    if not stripped:
        return None
    try:
        return str(ipaddress.ip_address(stripped))
    except ValueError:
        return None


def _client_ip(request: Request) -> str:
    """Resolve client IP without trusting arbitrary client-supplied X-Forwarded-For.

    Only when TRUSTED_PROXY_HEADERS=true (behind an edge proxy like Vercel that
    overwrites forwarded headers) do we consult proxy-provided IP headers.
    """
    if settings.TRUSTED_PROXY_HEADERS:
        for header in ("x-vercel-forwarded-for", "x-real-ip", "x-forwarded-for"):
            raw = request.headers.get(header)
            if not raw:
                continue
            first_hop = raw.split(",", 1)[0]
            parsed = _parse_valid_ip(first_hop)
            if parsed is not None:
                return parsed

    if request.client is not None and request.client.host:
        return request.client.host
    return "unknown"


def _raise_rate_limited(retry_after: int) -> None:
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many requests. Please try again later.",
        headers={"Retry-After": str(retry_after)},
    )


def enforce_login_rate_limit(request: Request, email: str) -> None:
    """Limit login attempts per client IP and normalized email."""
    key = f"login:{_client_ip(request)}:{email.strip().lower()}"
    retry_after = _get_active_limiter().check(
        key=key,
        limit=settings.LOGIN_RATE_LIMIT_ATTEMPTS,
        window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    )
    if retry_after is not None:
        _raise_rate_limited(retry_after)


def enforce_refresh_rate_limit(request: Request) -> None:
    """Limit token-refresh attempts per client IP."""
    key = f"refresh:{_client_ip(request)}"
    retry_after = _get_active_limiter().check(
        key=key,
        limit=settings.REFRESH_RATE_LIMIT_ATTEMPTS,
        window_seconds=settings.REFRESH_RATE_LIMIT_WINDOW_SECONDS,
    )
    if retry_after is not None:
        _raise_rate_limited(retry_after)
