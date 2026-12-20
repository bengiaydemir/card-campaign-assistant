"""Audit log: one JSON line per security-relevant event, on the "app.audit" logger.

The lines go to stdout with the rest of the log (12-factor): Docker collects them, and in
production they are shipped off the host, out of reach of the app's database role, so an
SQL injection cannot erase its own traces.

Never logged: passwords, tokens, password hashes. Logged: the client address (personal data
under KVKK/GDPR, so log retention must be limited), the user id and the username.

Each record is a single ``json.dumps`` line with ``ensure_ascii``: newlines, control
characters and Unicode line separators in any value are escaped, so no value can end the line
early and forge a record of its own (log injection).
"""

import json
import logging
from datetime import UTC, datetime

from fastapi import Request

from app.core.rate_limit import client_key

logger = logging.getLogger("app.audit")


def audit(
    event: str,
    outcome: str,
    request: Request,
    *,
    user_id: int | None = None,
    username: str | None = None,
    **details: str | int,
) -> None:
    record: dict[str, str | int | None] = {
        "at": datetime.now(UTC).isoformat(),
        "event": event,
        "outcome": outcome,
        "client": client_key(request),
        "user_id": user_id,
        "username": username,
        **details,
    }
    logger.info(json.dumps(record, ensure_ascii=True, separators=(",", ":")))
