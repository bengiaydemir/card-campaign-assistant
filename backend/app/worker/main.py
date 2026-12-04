"""Background worker process (campaign collection will run here in a later stage).

It shares the codebase and Docker image with the API but runs as a separate container,
so slow scraping/LLM jobs can never block API requests.

For now it only proves its lifecycle: it writes a heartbeat file every interval (used by
the Docker healthcheck) and stops cleanly on SIGTERM/SIGINT.
"""

import asyncio
import contextlib
import logging
import signal
import tempfile
import time
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import configure_logging

logger = logging.getLogger(__name__)

# /tmp in the container; the user's temp folder when run locally (e.g. on Windows).
HEARTBEAT_FILE = Path(tempfile.gettempdir()) / "worker-heartbeat"
HEARTBEAT_INTERVAL_SECONDS = 15.0


def write_heartbeat(path: Path) -> None:
    path.write_text(str(time.time()), encoding="utf-8")


async def run(
    stop: asyncio.Event,
    heartbeat_file: Path = HEARTBEAT_FILE,
    interval: float = HEARTBEAT_INTERVAL_SECONDS,
) -> None:
    logger.info("Worker started")
    while not stop.is_set():
        write_heartbeat(heartbeat_file)
        # Sleep until the next tick, but wake up immediately when asked to stop.
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval)
    logger.info("Worker stopped")


def install_stop_handlers(stop: asyncio.Event) -> None:
    """Set ``stop`` on SIGTERM (docker stop) and SIGINT (Ctrl+C)."""
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            # Windows event loops have no add_signal_handler: fall back to a plain handler
            # that hands the event over to the loop thread safely.
            signal.signal(sig, lambda *_: loop.call_soon_threadsafe(stop.set))


async def main() -> None:
    configure_logging(get_settings().log_level)
    stop = asyncio.Event()
    install_stop_handlers(stop)
    await run(stop)


if __name__ == "__main__":
    asyncio.run(main())
