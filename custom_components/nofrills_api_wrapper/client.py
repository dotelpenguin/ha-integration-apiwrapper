"""Send one request and describe the result. No Home Assistant imports."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
import ssl
import time

import httpx

from .const import AUTH_BASIC, AUTH_DIGEST
from .lenient import LenientHTTPError, LenientResponse, lenient_request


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
    used_lenient: bool = False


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
    auth: str,
    username: str | None,
    password: str | None,
    timeout: float,
    ssl_context: ssl.SSLContext | None = None,
    lenient: bool = False,
) -> SendResult:
    """Send the request. Never raises for network or HTTP errors.

    With lenient=False, httpx is used first. If the device's reply breaks the
    HTTP rules (httpx raises RemoteProtocolError), the request is sent again
    with the forgiving client and result.used_lenient is set, so the caller
    can go straight to the forgiving client next time.
    """
    start = time.monotonic()
    used_lenient = lenient
    error: str | None = None
    response: httpx.Response | LenientResponse | None = None
    if not lenient:
        try:
            response = await client.request(
                method, url, auth=make_auth(auth, username, password), timeout=timeout
            )
        except httpx.TimeoutException:
            error = f"Timed out after {timeout:g} s"
        except httpx.RemoteProtocolError:
            used_lenient = True
        except httpx.HTTPError as err:
            error = f"{type(err).__name__}: {err}" if str(err) else type(err).__name__
    if used_lenient:
        try:
            response = await lenient_request(
                url, method, auth, username, password, timeout, ssl_context
            )
        except TimeoutError:
            error = f"Timed out after {timeout:g} s"
        except LenientHTTPError as err:
            error = str(err)
    elapsed_ms = round((time.monotonic() - start) * 1000)
    if response is None:
        return SendResult(
            url=url,
            method=method,
            ok=False,
            error=error,
            elapsed_ms=elapsed_ms,
            used_lenient=used_lenient,
        )
    return SendResult(
        url=url,
        method=method,
        ok=response.is_success,
        status_code=response.status_code,
        body=response.text,
        elapsed_ms=elapsed_ms,
        used_lenient=used_lenient,
    )
