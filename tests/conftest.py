"""Pytest configuration and outbound network guard."""

from __future__ import annotations

import httpx
import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--live",
        action="store_true",
        default=False,
        help="Allow real outbound HTTP requests during live smoke tests.",
    )


@pytest.fixture(autouse=True)
def block_real_outbound_httpx(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent accidental outbound network calls in unit tests unless --live is passed."""
    if request.config.getoption("--live"):
        return

    local_hosts = {"127.0.0.1", "localhost", "::1", "testserver"}

    orig_async_send = httpx.AsyncClient.send
    orig_sync_send = httpx.Client.send

    async def guarded_async_send(self: httpx.AsyncClient, request: httpx.Request, *args, **kwargs):
        if isinstance(self._transport, httpx.MockTransport) or request.url.host in local_hosts:
            return await orig_async_send(self, request, *args, **kwargs)
        raise RuntimeError(f"Blocked outbound httpx AsyncClient request to {request.url} (pass --live to allow)")

    def guarded_sync_send(self: httpx.Client, request: httpx.Request, *args, **kwargs):
        if isinstance(self._transport, httpx.MockTransport) or request.url.host in local_hosts:
            return orig_sync_send(self, request, *args, **kwargs)
        raise RuntimeError(f"Blocked outbound httpx Client request to {request.url} (pass --live to allow)")

    monkeypatch.setattr(httpx.AsyncClient, "send", guarded_async_send)
    monkeypatch.setattr(httpx.Client, "send", guarded_sync_send)
