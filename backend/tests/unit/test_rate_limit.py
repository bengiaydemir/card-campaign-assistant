from types import SimpleNamespace
from typing import cast

import pytest
from fastapi import Request

from app.core.rate_limit import RateLimiter, client_key


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def limiter(clock: FakeClock, limit: int = 3, window: float = 60, **kwargs: int) -> RateLimiter:
    return RateLimiter(limit, window, clock=clock, **kwargs)


def test_requests_up_to_the_limit_are_allowed(clock: FakeClock) -> None:
    rate = limiter(clock)

    assert [rate.hit("a") for _ in range(3)] == [None, None, None]


def test_request_over_the_limit_waits_for_the_oldest_to_expire(clock: FakeClock) -> None:
    rate = limiter(clock)
    rate.hit("a")
    clock.now += 10
    rate.hit("a")
    rate.hit("a")

    # The first hit leaves the window 50 s from now.
    assert rate.hit("a") == pytest.approx(50)


def test_window_slides(clock: FakeClock) -> None:
    rate = limiter(clock)
    rate.hit("a")
    clock.now += 30
    rate.hit("a")
    rate.hit("a")

    clock.now += 30  # the first hit has just left the window
    assert rate.hit("a") is None
    assert rate.hit("a") is not None


def test_refused_requests_do_not_extend_the_wait(clock: FakeClock) -> None:
    rate = limiter(clock)
    for _ in range(3):
        rate.hit("a")
    for _ in range(100):
        clock.now += 0.5
        rate.hit("a")  # hammering while refused

    clock.now = 1000.0 + 60
    assert rate.hit("a") is None


def test_keys_are_counted_apart(clock: FakeClock) -> None:
    rate = limiter(clock, limit=1)
    rate.hit("a")

    assert rate.hit("a") is not None
    assert rate.hit("b") is None


def test_expired_keys_are_swept(clock: FakeClock) -> None:
    rate = limiter(clock)
    for n in range(50):
        rate.hit(f"client-{n}")

    clock.now += 61
    rate.hit("late")

    assert set(rate._hits) == {"late"}


def test_new_keys_are_refused_when_the_table_is_full(clock: FakeClock) -> None:
    rate = limiter(clock, max_keys=2)
    rate.hit("a")
    rate.hit("b")

    # Fail closed: memory stays bounded; known keys keep their own counts.
    assert rate.hit("c") == 60
    assert rate.hit("a") is None


# ---------------------------------------------------------------- client keys


def request_from(host: str | None) -> Request:
    client = None if host is None else SimpleNamespace(host=host, port=1234)
    return cast(Request, SimpleNamespace(client=client))


@pytest.mark.parametrize(
    ("host", "key"),
    [
        pytest.param("203.0.113.7", "203.0.113.7", id="ipv4"),
        # Every address of one /64 is one client: rotating through them does not help.
        pytest.param("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64", id="ipv6"),
        pytest.param("2001:db8:1:2:ffff::9", "2001:db8:1:2::/64", id="same-ipv6-network"),
        pytest.param("::ffff:203.0.113.7", "203.0.113.7", id="ipv4-mapped"),
        pytest.param("testclient", "testclient", id="not-an-address"),
        pytest.param(None, "unknown", id="no-client"),
    ],
)
def test_client_key(host: str | None, key: str) -> None:
    assert client_key(request_from(host)) == key
