"""Pick the parser the settings name."""

import httpx

from app.core.config import Settings
from app.llm.mock import MockParser
from app.llm.ollama import OllamaParser
from app.llm.types import PurchaseParser


def create_parser(settings: Settings) -> tuple[PurchaseParser, httpx.AsyncClient | None]:
    """The parser, and the HTTP client it uses (None for the mock), to close on shutdown."""
    if settings.llm_provider == "mock":
        return MockParser(), None
    client = httpx.AsyncClient(
        timeout=httpx.Timeout(settings.llm_timeout_seconds, connect=5),
        # The model service is an internal URL from configuration: never follow a redirect
        # it might send somewhere else.
        follow_redirects=False,
    )
    return OllamaParser(client, settings.ollama_url, settings.ollama_model), client
