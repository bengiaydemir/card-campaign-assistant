import json
import logging
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi import Request

from app.core.audit import audit


def request_from(host: str) -> Request:
    return cast(Request, SimpleNamespace(client=SimpleNamespace(host=host, port=1234)))


def audit_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.name == "app.audit"]


def test_record_is_one_json_line(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="app.audit")

    audit("login", "failed", request_from("203.0.113.7"), username="ayse_1", reason="x")

    (line,) = audit_lines(caplog)
    record: dict[str, Any] = json.loads(line)
    assert record.pop("at").endswith("+00:00")  # UTC, with its offset
    assert record == {
        "event": "login",
        "outcome": "failed",
        "client": "203.0.113.7",
        "user_id": None,
        "username": "ayse_1",
        "reason": "x",
    }


@pytest.mark.parametrize(
    "hostile",
    [
        pytest.param('ayse"}\n{"event":"login","outcome":"succeeded"', id="newline"),
        pytest.param("ayse\r\nforged", id="crlf"),
        pytest.param("ayse\u2028forged", id="unicode-line-separator"),
        pytest.param("ayse\x1b[31m", id="terminal-escape"),
    ],
)
def test_a_value_cannot_forge_a_record(caplog: pytest.LogCaptureFixture, hostile: str) -> None:
    caplog.set_level(logging.INFO, logger="app.audit")

    audit("login", "failed", request_from("203.0.113.7"), username=hostile)

    (line,) = audit_lines(caplog)
    # One line, printable ASCII only; the value survives intact inside it.
    assert line.isascii()
    assert line.isprintable()
    assert json.loads(line)["username"] == hostile
