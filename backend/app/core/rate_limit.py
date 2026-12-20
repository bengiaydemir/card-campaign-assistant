"""In-memory rate limiting: a sliding window of recent hits per key.

Each key keeps the times of its hits inside the window, never more than ``limit`` of them,
so a key costs at most ``limit`` floats. Keys whose hits have all expired are swept out once
per window, and the number of keys is capped: memory stays bounded however many clients
there are.

The counters live in this process only. With several instances (or uvicorn workers) each
counts on its own, so the real limit is multiplied by their number; a shared store such as
Redis would fix that (known limitation). Everything runs on the event loop with no await in
between, so no lock is needed.
"""

import ipaddress
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from fastapi import Request

# Far more distinct clients per window than this app will see; past it new keys are refused
# (fail closed) rather than letting the table grow without bound.
DEFAULT_MAX_KEYS = 100_000


class RateLimiter:
    def __init__(
        self,
        limit: int,
        window_seconds: float,
        *,
        max_keys: int = DEFAULT_MAX_KEYS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limit = limit
        self.window = window_seconds
        self._max_keys = max_keys
        # Monotonic: a wall-clock change (NTP, daylight saving) cannot reset or extend windows.
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._next_sweep = clock() + window_seconds

    def hit(self, key: str) -> float | None:
        """Count one request for ``key``. None if it is allowed; otherwise the seconds until
        the oldest hit leaves the window and a request is allowed again."""
        now = self._clock()
        if now >= self._next_sweep:
            self._sweep(now)
        hits = self._hits.get(key)
        if hits is None:
            if len(self._hits) >= self._max_keys:
                return self.window
            hits = self._hits[key] = deque()
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            # A refused request is not recorded: retrying does not push the wait further out.
            return hits[0] + self.window - now
        hits.append(now)
        return None

    def _sweep(self, now: float) -> None:
        cutoff = now - self.window
        for key in [key for key, hits in self._hits.items() if not hits or hits[-1] <= cutoff]:
            del self._hits[key]
        self._next_sweep = now + self.window


def client_key(request: Request) -> str:
    """The client's address as a rate-limit key.

    ``request.client`` is the TCP peer, or the address from X-Forwarded-For when uvicorn
    runs with --proxy-headers and the request came through a trusted proxy (uvicorn's
    FORWARDED_ALLOW_IPS). A client cannot pick its own key by sending that header directly.

    An IPv6 user usually holds a whole /64 and could rotate through it, so the /64 is the key.
    """
    host = request.client.host if request.client else "unknown"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        return str(ipaddress.IPv6Network((address, 64), strict=False))
    return str(address)


@dataclass(frozen=True)
class RateLimits:
    """One limiter per protected endpoint, created with each app (tests get fresh counters)."""

    # Every login runs Argon2 (64 MiB, tens of ms of CPU): this also caps the hashing work
    # one address can demand. With 15+ character passwords, 10 guesses a minute go nowhere.
    login: RateLimiter = field(default_factory=lambda: RateLimiter(10, 60))
    # Slows down mass sign-ups and probing which usernames are taken (409).
    register: RateLimiter = field(default_factory=lambda: RateLimiter(5, 3600))
    # Per signed-in user: each request runs several queries and the engine.
    recommendations: RateLimiter = field(default_factory=lambda: RateLimiter(60, 60))
    # Per signed-in user, tighter: each request asks the model (seconds of CPU on a local
    # one, money on a hosted one).
    text: RateLimiter = field(default_factory=lambda: RateLimiter(10, 60))
