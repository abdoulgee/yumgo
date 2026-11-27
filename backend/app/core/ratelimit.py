"""In-process rate limiting.

A fixed-window counter keyed by client identity and route. State lives in this
process, which is correct for a single worker — the deployment notes say to
run one, or to move this onto Redis. It is a speed bump against credential
stuffing and scraping, not a defence against a distributed attack; that
belongs at the edge (see `deploy/nginx.conf`, which also limits).
"""

import re
import threading
import time
from dataclasses import dataclass, field

from fastapi import HTTPException, Request, status

from app.config import settings

_LIMIT_PATTERN = re.compile(r"^\s*(\d+)\s*/\s*(second|minute|hour|day)\s*$", re.IGNORECASE)

_WINDOW_SECONDS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}


def parse_limit(spec: str) -> tuple[int, int]:
    """`"10/minute"` -> `(10, 60)`."""
    match = _LIMIT_PATTERN.match(spec)
    if not match:
        raise ValueError(f"Invalid rate limit specification: {spec!r}")
    return int(match.group(1)), _WINDOW_SECONDS[match.group(2).lower()]


@dataclass
class _Bucket:
    count: int = 0
    reset_at: float = 0.0


@dataclass
class RateLimiter:
    buckets: dict[str, _Bucket] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)
    #: Sweep expired buckets occasionally so a long-running process does not
    #: accumulate one entry per IP seen since boot.
    _last_sweep: float = 0.0

    def hit(self, key: str, limit: int, window: int) -> tuple[bool, int, int]:
        """Record a request. Returns `(allowed, remaining, retry_after)`."""
        now = time.monotonic()
        with self.lock:
            self._maybe_sweep(now)

            bucket = self.buckets.get(key)
            if bucket is None or bucket.reset_at <= now:
                bucket = _Bucket(count=0, reset_at=now + window)
                self.buckets[key] = bucket

            bucket.count += 1
            retry_after = max(1, int(bucket.reset_at - now))
            if bucket.count > limit:
                return False, 0, retry_after
            return True, limit - bucket.count, retry_after

    def _maybe_sweep(self, now: float) -> None:
        if now - self._last_sweep < 60:
            return
        self._last_sweep = now
        expired = [key for key, bucket in self.buckets.items() if bucket.reset_at <= now]
        for key in expired:
            del self.buckets[key]

    def reset(self) -> None:
        """Used by tests, and by nothing else."""
        with self.lock:
            self.buckets.clear()
            self._last_sweep = 0.0


limiter = RateLimiter()


def client_identity(request: Request) -> str:
    """Who to count against.

    A signed-in user is counted by id so that everyone behind one corporate
    NAT is not throttled together. Otherwise fall back to the peer address.
    `X-Forwarded-For` is only honoured when `TRUST_PROXY_HEADERS` is on —
    trusting it unconditionally lets any caller forge an identity and dodge
    the limit entirely.
    """
    user_id = getattr(request.state, "user_id", None)
    if user_id:
        return f"user:{user_id}"

    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return f"ip:{forwarded.split(',')[0].strip()}"

    return f"ip:{request.client.host if request.client else 'unknown'}"


class RateLimit:
    """Dependency applying a named limit to a route.

    Usage: `dependencies=[Depends(RateLimit("login", settings.rate_limit_login))]`
    """

    def __init__(self, name: str, spec: str):
        self.name = name
        self.limit, self.window = parse_limit(spec)

    def __call__(self, request: Request) -> None:
        if not settings.rate_limit_enabled:
            return

        key = f"{self.name}:{client_identity(request)}"
        allowed, remaining, retry_after = limiter.hit(key, self.limit, self.window)

        # Surfaced on every response so a well-behaved client can back off
        # before it gets refused.
        request.state.rate_limit = (self.limit, remaining, retry_after)

        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please slow down and try again shortly.",
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(self.limit),
                    "X-RateLimit-Remaining": "0",
                },
            )
