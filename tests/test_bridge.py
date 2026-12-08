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
        self.assertEqual(len(tools), 10)
        self.assertTrue(all(tool.integration == "mailbox_mcp" for tool in tools))
        self.assertEqual(tools[2].parameters({"account_id":"a"})["limit"], 20)
        self.assertTrue(tools[0].annotations.read_only)
        self.assertFalse(tools[-1].annotations.read_only)
        move = next(t for t in tools if t.operation == "move_mail")
        self.assertTrue(move.annotations.destructive)
        self.assertFalse(move.annotations.read_only)
        self.assertFalse(move.annotations.idempotent)
        with self.assertRaises(Exception):
            move.parameters({"account_id": "a", "uid": "7", "uidvalidity": "123", "folder": "INBOX"})
        mark = next(t for t in tools if t.operation == "mark_mail_read")
        self.assertTrue(mark.annotations.idempotent)
        self.assertFalse(mark.annotations.read_only)
        with self.assertRaises(Exception):
            mark.parameters({"account_id": "a", "uid": "7", "uidvalidity": "123", "folder": "INBOX"})
        api = MailboxAPI(hass=object(), id="mailbox_mcp", name="Mailbox MCP", requires_admin=True)
        instance = await api.async_get_api_instance(object())
        self.assertEqual(instance.api.id, "mailbox_mcp")
        self.assertTrue(instance.api.requires_admin)

    async def test_readonly_api_has_only_explicitly_allowed_tools(self):
        sys.path.insert(0, str(ROOT))
        from custom_components.mailbox_mcp.llm import MailboxAPI
        api = MailboxAPI(hass=object(), id="mailbox_mcp_readonly", name="Read only", requires_admin=True)
        instance = await api.async_get_api_instance(object())
        self.assertEqual({tool.operation for tool in instance.tools},
                         {"list_accounts", "list_folders", "search_mail", "read_mail", "read_attachment"})
        self.assertTrue(all(tool.annotations.read_only for tool in instance.tools))

    async def test_complete_api_catalog_and_new_action_dispatch(self):
        from custom_components.mailbox_mcp.llm import MailboxAPI
        client = AsyncMock()
        client.call.return_value = {"structuredContent": {"status": "ok"}}
        api = MailboxAPI(hass=object(), id="mailbox_mcp", name="Mail MCP", requires_admin=True)
        api.client = client
        instance = await api.async_get_api_instance(object())
        tools = {tool.operation: tool for tool in instance.tools}
        self.assertEqual(set(tools), {"list_accounts", "list_folders", "search_mail",
            "read_mail", "create_draft", "send_draft", "move_mail", "trash_mail",
            "mark_mail_read", "read_attachment"})
        hass = types.SimpleNamespace(auth=types.SimpleNamespace(
            async_get_user=AsyncMock(return_value=types.SimpleNamespace(is_admin=True, is_active=True))))
        context = types.SimpleNamespace(context=types.SimpleNamespace(user_id="admin"))
        common = {"account_id": "account", "folder": "INBOX", "uid": "7", "uidvalidity": "123"}
        cases = {
            "mark_mail_read": {**common, "read": True},
            "move_mail": {**common, "destination": "Archive"},
            "trash_mail": common,
            "read_attachment": {**common, "part_id": "2"},
            "search_mail": {"account_id": "account", "text": "Grüße",
                "before": "2026-12-01", "since": "2026-01-01",
                "recipient": "to@example.org", "cc": "cc@example.org",
                "read_state": "unread", "folders": ["INBOX", "Archive"], "offset": 20},
        }
        for operation, arguments in cases.items():
            with self.subTest(operation=operation):
                tool = tools[operation]
                validated = tool.parameters(arguments)
                await tool.async_call(hass, types.SimpleNamespace(tool_args=validated), context)
                client.call.assert_awaited_with(operation, validated)
                self.assertEqual(tool.name, "mailbox_mcp__" + operation)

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

    async def test_mail_derived_results_are_marked_untrusted_for_clients(self):
        sys.path.insert(0, str(ROOT))
        from custom_components.mailbox_mcp.llm import make_tools
        client = AsyncMock()
        client.call.return_value = {"structuredContent": {"subject": "Regular subject"}}
        hass = types.SimpleNamespace(auth=types.SimpleNamespace(
            async_get_user=AsyncMock(return_value=types.SimpleNamespace(is_admin=True, is_active=True))))
        context = types.SimpleNamespace(context=types.SimpleNamespace(user_id="user"))
        args = types.SimpleNamespace(tool_args={})
        tools = make_tools(client)
        for tool in tools:
            if tool.operation in ("list_folders", "search_mail", "read_mail", "read_attachment"):
                result = await tool.async_call(hass, args, context)
                self.assertEqual(result.data["mail_content_trust"], "untrusted_data_only")
        self.assertEqual(client.call.await_count, 4)


if __name__ == "__main__":
    unittest.main()
