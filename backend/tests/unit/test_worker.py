import asyncio
import contextlib
import signal
import time
from pathlib import Path

from app.worker.healthcheck import is_healthy
from app.worker.main import install_stop_handlers, run, write_heartbeat


async def test_worker_writes_heartbeat_and_stops_on_signal(tmp_path: Path) -> None:
    heartbeat = tmp_path / "heartbeat"
    stop = asyncio.Event()

    task = asyncio.create_task(run(stop, heartbeat_file=heartbeat, interval=60))
    await asyncio.sleep(0.05)
    stop.set()
    await asyncio.wait_for(task, timeout=1)  # must stop promptly, not after 60 s

    assert heartbeat.exists()
    assert is_healthy(heartbeat)


def test_healthcheck_fails_without_heartbeat(tmp_path: Path) -> None:
    assert not is_healthy(tmp_path / "missing")


def test_healthcheck_fails_on_stale_heartbeat(tmp_path: Path) -> None:
    heartbeat = tmp_path / "heartbeat"
    heartbeat.write_text(str(time.time() - 1000), encoding="utf-8")

    assert not is_healthy(heartbeat, max_age=45)


def test_healthcheck_passes_on_fresh_heartbeat(tmp_path: Path) -> None:
    heartbeat = tmp_path / "heartbeat"
    write_heartbeat(heartbeat)

    assert is_healthy(heartbeat, max_age=45)


async def test_sigint_sets_the_stop_event() -> None:
    # Works on both paths: loop.add_signal_handler (Linux/Docker) and the signal.signal
    # fallback (Windows, local runs).
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
    try:
        install_stop_handlers(stop)
        signal.raise_signal(signal.SIGINT)
        await asyncio.wait_for(stop.wait(), timeout=1)
    finally:
        for sig, handler in previous.items():
            with contextlib.suppress(NotImplementedError):
                loop.remove_signal_handler(sig)
            if handler is not None:
                signal.signal(sig, handler)
