"""Offline transport tests; no Home Assistant installation is required."""
import asyncio
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock

ROOT = Path(__file__).resolve().parents[1]
# Load the transport module without executing the HA integration's __init__.
PACKAGE = "mailbox_bridge_test"
package = types.ModuleType(PACKAGE)
package.__path__ = [str(ROOT / "custom_components/mailbox_mcp")]
sys.modules[PACKAGE] = package
client_module = __import__(PACKAGE + ".client", fromlist=["client"])
MailboxClient = client_module.MailboxClient
BridgeError = client_module.BridgeError
BridgeAuthError = client_module.BridgeAuthError


class Response:
    def __init__(self, status, value, headers=None):
        self.status = status
        self.value = value
        self.headers = headers or {}
        self.content = self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def iter_chunked(self, size):
        yield json.dumps(self.value).encode()


class Session:
    def __init__(self, result=None, status=200, error=False):
        self.requests = []
        self.result = result or {"structuredContent": {"status": "sent"}, "isError": False}
        self.status = status
        self.error = error
        self.wrong_id = False
        self.tool_timeout = False

    def post(self, url, **kwargs):
        self.requests.append((url, kwargs))
        payload = kwargs["json"]
        method = payload["method"]
        if self.tool_timeout and method == "tools/call":
            raise TimeoutError()
        if method == "notifications/initialized":
            return Response(202, {})
        if method == "initialize":
            result = {"protocolVersion": "2025-06-18"}
        elif method == "tools/list":
            result = {"tools": [{"name": name} for name in client_module.TOOL_NAMES]}
        else:
            result = self.result
        value = {"jsonrpc": "2.0", "id": "wrong" if self.wrong_id else payload["id"], "result": result}
        if self.error:
            value = {"jsonrpc": "2.0", "id": payload["id"], "error": {"code": -1}}
        return Response(self.status, value)


class BridgeTests(unittest.IsolatedAsyncioTestCase):
    def client(self, session):
        return MailboxClient(session, "http://local-mailbox-mcp:8000/mcp", "t" * 40)

    async def test_handshake_and_tool_call(self):
        session = Session()
        result = await self.client(session).call("send_draft", {"draft_id": "draft", "confirmation": "SEND"})
        self.assertEqual(result["structuredContent"]["status"], "sent")
        self.assertEqual([x[1]["json"]["method"] for x in session.requests],
                         ["initialize", "notifications/initialized", "tools/call"])
        self.assertEqual(session.requests[2][1]["headers"]["MCP-Protocol-Version"], "2025-06-18")
        self.assertFalse(session.requests[2][1]["allow_redirects"])
        self.assertEqual(session.requests[2][1]["headers"]["Authorization"], "Bearer " + "t" * 40)

    async def test_internal_auth_rejected(self):
        with self.assertRaises(BridgeAuthError):
            await self.client(Session(status=401)).check()

    async def test_redirect_is_not_followed(self):
        session = Session(status=302)
        with self.assertRaises(BridgeError):
            await self.client(session).check()
        self.assertEqual(len(session.requests), 1)

    async def test_send_timeout_does_not_retry(self):
        session = Session()
        session.tool_timeout = True
        with self.assertRaises(BridgeError):
            await self.client(session).call("send_draft", {"draft_id": "draft", "confirmation": "SEND"})
        self.assertEqual(sum(r[1]["json"]["method"] == "tools/call" for r in session.requests), 1)

    async def test_unknown_tool_never_reaches_backend(self):
        session = Session()
        with self.assertRaises(BridgeError):
            await self.client(session).call("delete_all", {})
        self.assertEqual(session.requests, [])

    async def test_mismatched_response_id(self):
        session = Session()
        session.wrong_id = True
        with self.assertRaises(BridgeError):
            await self.client(session).check()

    async def test_jsonrpc_error(self):
        with self.assertRaises(BridgeError):
            await self.client(Session(error=True)).check()

    async def test_backend_check_is_read_only(self):
        session = Session()
        await self.client(session).check()
        self.assertEqual(session.requests[-1][1]["json"]["method"], "tools/list")

    def test_credentials_not_allowed_in_url(self):
        for url in ["http://user:password@host/mcp", "http://host/mcp?token=secret", "file:///mcp", "http://host:invalid/mcp"]:
            with self.assertRaises(ValueError):
                MailboxClient(Session(), url, "t" * 40)


# These tests run against real Home Assistant in CI; skip explicitly when unavailable.
try:
    import homeassistant
    HAS_HA = True
except ImportError:
    HAS_HA = False


@unittest.skipUnless(HAS_HA, "Home Assistant is not installed")
class HomeAssistantContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_registration_schemas_and_annotations(self):
        sys.path.insert(0, str(ROOT))
        from custom_components.mailbox_mcp.llm import MailboxAPI, make_tools
        tools = make_tools(AsyncMock())
        self.assertEqual(len(tools), 5)
        self.assertTrue(all(tool.integration == "mailbox_mcp" for tool in tools))
        self.assertEqual(tools[1].parameters({})["limit"], 20)
        self.assertTrue(tools[0].annotations.read_only)
        self.assertFalse(tools[-1].annotations.read_only)
        api = MailboxAPI(hass=object(), id="mailbox_mcp", name="Mailbox MCP", requires_admin=True)
        instance = await api.async_get_api_instance(object())
        self.assertEqual(instance.api.id, "mailbox_mcp")
        self.assertTrue(instance.api.requires_admin)

    async def test_admin_guard_and_error_propagation(self):
        sys.path.insert(0, str(ROOT))
        from custom_components.mailbox_mcp.llm import make_tools
        from homeassistant.exceptions import HomeAssistantError
        client = AsyncMock()
        tool = make_tools(client)[0]
        hass = types.SimpleNamespace(auth=types.SimpleNamespace(async_get_user=AsyncMock()))
        context = types.SimpleNamespace(context=types.SimpleNamespace(user_id="user"))
        args = types.SimpleNamespace(tool_args={})
        for user in [None, types.SimpleNamespace(is_admin=False, is_active=True), types.SimpleNamespace(is_admin=True, is_active=False)]:
            hass.auth.async_get_user.return_value = user
            with self.assertRaises(HomeAssistantError):
                await tool.async_call(hass, args, context)
        client.call.assert_not_called()
        hass.auth.async_get_user.return_value = types.SimpleNamespace(is_admin=True, is_active=True)
        client.call.return_value = {"isError": True, "content": [{"type": "text", "text": "failed"}]}
        result = await tool.async_call(hass, args, context)
        self.assertTrue(result.error)


if __name__ == "__main__":
    unittest.main()
