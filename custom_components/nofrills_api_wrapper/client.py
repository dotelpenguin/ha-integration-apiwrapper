"""Send one request and describe the result. No Home Assistant imports."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
import time

import httpx

from .const import AUTH_BASIC, AUTH_DIGEST


@dataclass
class SendResult:
    """What happened when a request was sent."""

    url: str
    method: str
    ok: bool
    status_code: int | None = None
    body: str = ""
    error: str | None = None
    elapsed_ms: int = 0
    sent_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def make_auth(auth: str, username: str | None, password: str | None) -> httpx.Auth | None:
    """Return an httpx auth object for the chosen auth type."""
    if auth == AUTH_BASIC:
        return httpx.BasicAuth(username or "", password or "")
    if auth == AUTH_DIGEST:
        return httpx.DigestAuth(username or "", password or "")
    return None


async def send_request(
    client: httpx.AsyncClient,
    url: str,
    method: str,
    auth: httpx.Auth | None,
    timeout: float,
) -> SendResult:
    """Send the request. Never raises for network or HTTP errors."""
    start = time.monotonic()
    try:
        response = await client.request(method, url, auth=auth, timeout=timeout)
    except httpx.TimeoutException:
        error = f"Timed out after {timeout:g} s"
    except httpx.HTTPError as err:
        error = f"{type(err).__name__}: {err}" if str(err) else type(err).__name__
    else:
        return SendResult(
            url=url,
            method=method,
            ok=response.is_success,
            status_code=response.status_code,
            body=response.text,
            elapsed_ms=round((time.monotonic() - start) * 1000),
        )
    return SendResult(
        url=url,
        method=method,
        ok=False,
        error=error,
        elapsed_ms=round((time.monotonic() - start) * 1000),
    )
