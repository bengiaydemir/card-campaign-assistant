"""Docker healthcheck for the worker: healthy if the heartbeat is recent.

Usage: ``python -m app.worker.healthcheck`` (exit code 0 = healthy, 1 = unhealthy).
"""

import sys
import time
from pathlib import Path

from app.worker.main import HEARTBEAT_FILE, HEARTBEAT_INTERVAL_SECONDS

MAX_AGE_SECONDS = HEARTBEAT_INTERVAL_SECONDS * 3


def is_healthy(path: Path = HEARTBEAT_FILE, max_age: float = MAX_AGE_SECONDS) -> bool:
    try:
        last_beat = float(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return time.time() - last_beat < max_age


if __name__ == "__main__":
    sys.exit(0 if is_healthy() else 1)
