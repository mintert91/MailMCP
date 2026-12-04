"""Small JSON Streamable-HTTP client for our stateless local add-on.

Uses the HA-owned aiohttp session, but never forwards a Home Assistant OAuth token.
No automatic retries: a timed-out send may already have reached the SMTP server.
"""
import asyncio
import json
import secrets
from urllib.parse import urlsplit

from .const import TOOL_NAMES

MAX_RESPONSE = 2 * 1024 * 1024
PROTOCOLS = {"2025-03-26", "2025-06-18", "2025-11-25"}


class BridgeError(Exception):
    """Backend cannot be reached or violated the expected protocol."""


class BridgeAuthError(BridgeError):
    """The internal add-on credential was rejected."""


def validate_url(value):
    """Keep credentials out of URLs and reject query-string/token transports."""
    url = urlsplit(value)
    if (url.scheme not in {"http", "https"} or not url.hostname
            or url.username or url.password or url.query or url.fragment
            or url.path.rstrip("/") != "/mcp"):
        raise ValueError("Backend-URL muss http(s)://HOST:PORT/mcp sein, ohne Zugangsdaten oder Query")
    try:
        url.port
    except ValueError as err:
        raise ValueError("Ungültiger Port") from err
    return value.rstrip("/")


class MailboxClient:
    def __init__(self, session, url, token):
        self.session = session
        self.url = validate_url(url)
        if not isinstance(token, str) or len(token) < 32 or any(c in token for c in "\r\n"):
            raise ValueError("Internes Token muss mindestens 32 Zeichen haben")
        self._token = token

    async def _rpc(self, method, params, protocol=None, notification=False):
        ident = secrets.token_hex(12)
        payload = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notification:
            payload["id"] = ident
        headers = {"Authorization": "Bearer " + self._token,
                   "Accept": "application/json, text/event-stream"}
        if protocol:
            headers["MCP-Protocol-Version"] = protocol
        try:
            async with asyncio.timeout(50):
                async with self.session.post(self.url, json=payload, headers=headers,
                                             allow_redirects=False) as response:
                    if response.status in (401, 403):
                        raise BridgeAuthError("Internes Add-on-Token wurde abgelehnt")
                    if notification and response.status in (200, 202, 204):
                        return {}
                    if response.status != 200:
                        raise BridgeError(f"Add-on antwortet mit HTTP {response.status}")
                    if response.headers.get("Mcp-Session-Id"):
                        raise BridgeError("Add-on muss im stateless-Modus laufen")
                    content = bytearray()
                    async for chunk in response.content.iter_chunked(65536):
                        content.extend(chunk)
                        if len(content) > MAX_RESPONSE:
                            raise BridgeError("Add-on-Antwort ist zu groß")
                    data = json.loads(content)
        except (BridgeError, BridgeAuthError):
            raise
        except Exception as err:
            # Do not include URLs, raw provider errors, headers or message bodies.
            raise BridgeError("Add-on-Anfrage fehlgeschlagen; Versandstatus vor erneutem Senden prüfen") from err
        if not isinstance(data, dict) or data.get("jsonrpc") != "2.0" or data.get("id") != ident:
            raise BridgeError("Ungültige JSON-RPC-Antwort")
        if "error" in data or not isinstance(data.get("result"), dict):
            raise BridgeError("Add-on hat die Anfrage abgelehnt")
        return data["result"]

    async def _initialize(self):
        result = await self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "home-assistant-mailbox-mcp", "version": "0.2.0"}})
        protocol = result.get("protocolVersion")
        if protocol not in PROTOCOLS:
            raise BridgeError("Nicht unterstützte MCP-Protokollversion")
        await self._rpc("notifications/initialized", {}, protocol, notification=True)
        return protocol

    async def check(self):
        protocol = await self._initialize()
        result = await self._rpc("tools/list", {}, protocol)
        names = {tool.get("name") for tool in result.get("tools", [])}
        if not set(TOOL_NAMES).issubset(names):
            raise BridgeError("Benötigte Mail-Werkzeuge fehlen im Add-on")

    async def call(self, name, arguments):
        if name not in TOOL_NAMES:
            raise BridgeError("Unbekanntes Mail-Werkzeug")
        protocol = await self._initialize()
        return await self._rpc("tools/call", {"name": name, "arguments": arguments}, protocol)
