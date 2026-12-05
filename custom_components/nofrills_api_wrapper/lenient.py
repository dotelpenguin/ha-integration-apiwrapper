"""A forgiving HTTP/1.1 client for devices with malformed replies.

Some embedded devices send headers that strict parsers reject, for example
``Content- type: text/xml``. httpx refuses such a reply. This module sends
the same request over a plain socket and parses the reply loosely: header
names are trimmed of spaces and lowercased, and lines without a colon are
skipped. It supports basic and digest auth. No Home Assistant imports.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import os
import re
import ssl
from urllib.parse import urlsplit

from .const import AUTH_BASIC, AUTH_DIGEST

MAX_RESPONSE_BYTES = 4 * 1024 * 1024


class LenientHTTPError(Exception):
    """The device could not be reached or its reply could not be read at all."""


class LenientResponse:
    """Status, headers and decoded body of a reply."""

    def __init__(self, status_code: int, headers: dict[str, str], content: bytes) -> None:
        """Store the parsed reply."""
        self.status_code = status_code
        self.headers = headers
        self.content = content

    @property
    def is_success(self) -> bool:
        """True for 2xx."""
        return 200 <= self.status_code < 300

    @property
    def text(self) -> str:
        """The body as text, using the declared charset when there is one."""
        match = re.search(r"charset=([\w\-]+)", self.headers.get("content-type", ""), re.I)
        encoding = match.group(1) if match else "utf-8"
        try:
            return self.content.decode(encoding, errors="replace")
        except LookupError:
            return self.content.decode("utf-8", errors="replace")


def parse_response(raw: bytes) -> LenientResponse:
    """Parse a full raw HTTP reply, tolerating malformed header lines."""
    head, sep, body = raw.partition(b"\r\n\r\n")
    if not sep:
        head, sep, body = raw.partition(b"\n\n")
    lines = re.split(rb"\r?\n", head)
    match = re.match(rb"HTTP/\d(?:\.\d)?\s+(\d{3})", lines[0].strip())
    if not match:
        raise LenientHTTPError("The device's reply does not start with an HTTP status line")
    headers: dict[str, str] = {}
    for line in lines[1:]:
        name, colon, value = line.partition(b":")
        if not colon:
            continue
        key = re.sub(r"\s+", "", name.decode("latin-1")).lower()
        if key:
            headers[key] = value.decode("latin-1").strip()
    if "chunked" in headers.get("transfer-encoding", "").lower():
        body = _dechunk(body)
    elif (length := headers.get("content-length", "")).isdigit():
        body = body[: int(length)]
    return LenientResponse(int(match.group(1)), headers, body)


def _dechunk(data: bytes) -> bytes:
    out = bytearray()
    while data:
        size_line, sep, rest = data.partition(b"\r\n")
        if not sep:
            break
        try:
            size = int(size_line.split(b";")[0].strip() or b"0", 16)
        except ValueError:
            break
        if size == 0:
            break
        out += rest[:size]
        data = rest[size + 2 :]
    return bytes(out)


def _parse_challenge(header: str) -> dict[str, str]:
    _, _, params = header.partition(" ")
    return {
        key.lower(): quoted if quoted else bare
        for key, quoted, bare in re.findall(r'(\w+)\s*=\s*(?:"([^"]*)"|([^\s,]+))', params)
    }


def digest_header(
    challenge: str, method: str, uri: str, username: str, password: str, cnonce: str | None = None
) -> str:
    """Build a Digest Authorization header (MD5, MD5-sess, SHA-256; qop auth)."""
    params = _parse_challenge(challenge)
    algorithm = params.get("algorithm", "MD5")
    hash_name = "sha256" if algorithm.upper().startswith("SHA-256") else "md5"

    def h(text: str) -> str:
        return hashlib.new(hash_name, text.encode()).hexdigest()

    realm, nonce = params.get("realm", ""), params.get("nonce", "")
    cnonce = cnonce or os.urandom(8).hex()
    nc = "00000001"
    ha1 = h(f"{username}:{realm}:{password}")
    if algorithm.lower().endswith("-sess"):
        ha1 = h(f"{ha1}:{nonce}:{cnonce}")
    ha2 = h(f"{method}:{uri}")
    qops = [q.strip() for q in params.get("qop", "").split(",") if q.strip()]
    parts = [
        f'username="{username}"',
        f'realm="{realm}"',
        f'nonce="{nonce}"',
        f'uri="{uri}"',
        f"algorithm={algorithm}",
    ]
    if "auth" in qops:
        response = h(f"{ha1}:{nonce}:{nc}:{cnonce}:auth:{ha2}")
        parts += ["qop=auth", f"nc={nc}", f'cnonce="{cnonce}"']
    else:
        response = h(f"{ha1}:{nonce}:{ha2}")
    parts.append(f'response="{response}"')
    if "opaque" in params:
        parts.append(f'opaque="{params["opaque"]}"')
    return "Digest " + ", ".join(parts)


async def _exchange(
    url: str, method: str, headers: dict[str, str], ssl_context: ssl.SSLContext | None
) -> LenientResponse:
    parts = urlsplit(url)
    https = parts.scheme == "https"
    port = parts.port or (443 if https else 80)
    target = parts.path or "/"
    if parts.query:
        target += f"?{parts.query}"
    host_header = parts.hostname if parts.port is None else f"{parts.hostname}:{parts.port}"
    lines = [f"{method} {target} HTTP/1.1", f"Host: {host_header}"]
    lines += [f"{k}: {v}" for k, v in headers.items()]
    lines += ["Accept: */*", "Connection: close"]
    if method != "GET":
        lines.append("Content-Length: 0")
    request = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1")
    try:
        reader, writer = await asyncio.open_connection(
            parts.hostname, port, ssl=ssl_context if https else None
        )
    except OSError as err:
        raise LenientHTTPError(f"Could not connect: {err}") from err
    try:
        writer.write(request)
        await writer.drain()
        raw = await reader.read(MAX_RESPONSE_BYTES)
        while raw and len(raw) < MAX_RESPONSE_BYTES:
            chunk = await reader.read(MAX_RESPONSE_BYTES - len(raw))
            if not chunk:
                break
            raw += chunk
    except OSError as err:
        raise LenientHTTPError(f"Connection error: {err}") from err
    finally:
        writer.close()
    if not raw:
        raise LenientHTTPError("The device closed the connection without replying")
    return parse_response(raw)


async def lenient_request(
    url: str,
    method: str,
    auth: str,
    username: str | None,
    password: str | None,
    timeout: float,
    ssl_context: ssl.SSLContext | None = None,
) -> LenientResponse:
    """Send one request, answering a digest challenge if needed."""
    headers: dict[str, str] = {}
    if auth == AUTH_BASIC:
        token = base64.b64encode(f"{username or ''}:{password or ''}".encode()).decode()
        headers["Authorization"] = f"Basic {token}"
    async with asyncio.timeout(timeout):
        response = await _exchange(url, method, headers, ssl_context)
        challenge = response.headers.get("www-authenticate", "")
        if (
            auth == AUTH_DIGEST
            and response.status_code == 401
            and challenge.lower().startswith("digest")
        ):
            parts = urlsplit(url)
            uri = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
            headers["Authorization"] = digest_header(
                challenge, method, uri, username or "", password or ""
            )
            response = await _exchange(url, method, headers, ssl_context)
    return response
