"""Tests for the forgiving client, against a fake device on localhost."""

import asyncio

from custom_components.nofrills_api_wrapper.client import send_request
from custom_components.nofrills_api_wrapper.lenient import (
    digest_header,
    lenient_request,
    parse_response,
)

MALFORMED = (
    b"HTTP/1.1 200 OK\r\n"
    b"Content- type: text/xml\r\n"
    b"garbage line without colon\r\n"
    b"Content-Length: 10\r\n\r\n"
    b"<ok>1</ok>EXTRA"
)


def test_parse_malformed_headers():
    response = parse_response(MALFORMED)
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/xml"
    assert response.text == "<ok>1</ok>"


def test_parse_chunked():
    raw = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n2\r\nde\r\n0\r\n\r\n"
    assert parse_response(raw).text == "abcde"


def test_digest_header_known_answer():
    # RFC 2617 section 3.5 example.
    challenge = (
        'Digest realm="testrealm@host.com", qop="auth,auth-int", '
        'nonce="dcd98b7102dd2f0e8b11d0f600bfb0c093", opaque="5ccc069c403ebaf9f0171e9517f40e41"'
    )
    header = digest_header(
        challenge, "GET", "/dir/index.html", "Mufasa", "Circle Of Life", cnonce="0a4f113b"
    )
    assert 'response="6629fae49393a05397450978507c4ef1"' in header
    assert 'opaque="5ccc069c403ebaf9f0171e9517f40e41"' in header


class FakeDevice:
    """A tiny server that always sends a malformed header."""

    def __init__(self, require: str | None = None) -> None:
        self.require = require
        self.requests: list[bytes] = []

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        data = await reader.readuntil(b"\r\n\r\n")
        self.requests.append(data)
        if self.require and f"Authorization: {self.require}".encode() not in data:
            writer.write(
                b"HTTP/1.1 401 Unauthorized\r\n"
                b'WWW-Authenticate: Digest realm="enc", nonce="n1", qop="auth"\r\n'
                b"Content- type: text/html\r\n\r\n"
            )
        else:
            writer.write(MALFORMED)
        await writer.drain()
        writer.close()

    async def __aenter__(self) -> str:
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        port = self.server.sockets[0].getsockname()[1]
        return f"http://127.0.0.1:{port}"

    async def __aexit__(self, *exc) -> None:
        self.server.close()
        await self.server.wait_closed()


async def test_lenient_basic_auth(socket_enabled):
    device = FakeDevice()
    async with device as base:
        response = await lenient_request(
            f"{base}/setpro.cgi?playindex=2", "GET", "basic", "admin", "pw", 5
        )
    assert response.status_code == 200
    assert response.text == "<ok>1</ok>"
    first_line, *rest = device.requests[0].decode().split("\r\n")
    assert first_line == "GET /setpro.cgi?playindex=2 HTTP/1.1"
    assert "Authorization: Basic YWRtaW46cHc=" in rest


async def test_lenient_digest_auth(socket_enabled):
    device = FakeDevice(require="Digest")
    async with device as base:
        response = await lenient_request(f"{base}/x?a=1", "GET", "digest", "admin", "pw", 5)
    assert response.status_code == 200
    assert len(device.requests) == 2
    assert b'uri="/x?a=1"' in device.requests[1]


async def test_send_request_falls_back_on_malformed_header(socket_enabled):
    """The real httpx client rejects 'Content- type'; the fallback reads it."""
    import httpx

    device = FakeDevice()
    async with device as base, httpx.AsyncClient() as client:
        result = await send_request(
            client, f"{base}/setpro.cgi?playindex=2", "GET", "basic", "admin", "pw", 5
        )
    assert result.used_lenient
    assert result.ok
    assert result.body == "<ok>1</ok>"
    assert result.error is None
