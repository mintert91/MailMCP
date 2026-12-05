"""Permission policy and executor tests without Home Assistant dependencies."""
import asyncio
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, Mock

ROOT = Path(__file__).resolve().parents[1]
NAME = "mailbox_options_test"
package = types.ModuleType(NAME)
package.__path__ = [str(ROOT / "custom_components/mailbox_mcp")]
sys.modules[NAME] = package
from mailbox_options_test.client import AccountRouter, BridgeError, MailboxClient
from mailbox_options_test.permissions import (
    ACTION_PERMISSIONS, PERMISSION_KEYS, account_permissions, permission_options,
)


class PolicyTests(unittest.TestCase):
    def test_existing_sending_preference_and_new_defaults(self):
        for sending in (True, False):
            flags = account_permissions({"enable_send": sending}, {})
            self.assertEqual(flags["enable_send"], sending)
            self.assertFalse(any(flags[key] for key in PERMISSION_KEYS if key != "enable_send"))

    def test_options_override_and_persist_without_credentials(self):
        credentials = {"email": "test@example.org", "password": "private-test-password",
                       "smtp_password": "smtp-test-password", "enable_send": False}
        original = dict(credentials)
        options = permission_options(credentials, {}, {"enable_move": True, "enable_send": True})
        self.assertEqual(credentials, original)
        self.assertEqual(set(options), set(PERMISSION_KEYS))
        self.assertNotIn("password", json.dumps(options))
        restored = json.loads(json.dumps(options))
        self.assertTrue(account_permissions(credentials, restored)["enable_move"])
        self.assertTrue(account_permissions(credentials, restored)["enable_send"])

    def test_reject_unknown_fields_and_non_boolean_values(self):
        for update in ({"password": "new"}, {"enable_send": "false"}, {"enable_move": 1}):
            with self.assertRaises(ValueError):
                permission_options({}, {}, update)
        self.assertFalse(account_permissions({}, {"enable_move": "true"})["enable_move"])


class ClientTests(unittest.IsolatedAsyncioTestCase):
    def make_client(self, flags, tools):
        async def execute(fn):
            return fn()
        hass = types.SimpleNamespace(async_add_executor_job=AsyncMock(side_effect=execute))
        return MailboxClient(hass, tools, lambda: account_permissions({}, flags))

    async def test_every_registered_mutation_is_checked(self):
        # Future mail handlers use these operation names and cannot bypass the policy.
        for action, permission in ACTION_PERMISSIONS.items():
            handler = Mock(return_value={"ok": True})
            flags = {key: False for key in PERMISSION_KEYS}
            client = self.make_client(flags, {action: handler})
            with self.assertRaises(BridgeError):
                await client.call(action, {})
            handler.assert_not_called()
            client.hass.async_add_executor_job.assert_not_called()
            flags[permission] = True
            self.assertEqual((await client.call(action, {}))["structuredContent"], {"ok": True})
            handler.assert_called_once()

    async def test_revocation_while_executor_is_queued(self):
        flags = {"enable_send": True}
        handler = Mock()
        client = self.make_client(flags, {"send_draft": handler})
        async def queued(fn):
            flags["enable_send"] = False
            return fn()
        client.hass.async_add_executor_job.side_effect = queued
        with self.assertRaisesRegex(BridgeError, "disabled"):
            await client.call("send_draft", {})
        handler.assert_not_called()

    async def test_read_and_search_do_not_require_mutation_permissions(self):
        for action in ("search_mail", "read_mail", "list_folders"):
            handler = Mock(return_value={})
            await self.make_client({"enable_send": False}, {action: handler}).call(action, {})
            handler.assert_called_once()

    async def test_two_accounts_are_isolated_and_listing_is_current(self):
        a, b = Mock(return_value={}), Mock(return_value={})
        flags_a = {"enable_send": False, "enable_move": True}
        flags_b = {"enable_send": True, "enable_move": False}
        router = AccountRouter()
        router.accounts = {
            "a": ("a@example.org", False, self.make_client(flags_a, {"send_draft": a})),
            "b": ("b@example.org", True, self.make_client(flags_b, {"send_draft": b})),
        }
        with self.assertRaises(BridgeError):
            await router.call("send_draft", {"account_id": "a"})
        await router.call("send_draft", {"account_id": "b"})
        a.assert_not_called()
        b.assert_called_once()
        flags_b["enable_send"] = False
        accounts = (await router.call("list_accounts", {}))["structuredContent"]["accounts"]
        self.assertFalse(accounts[1]["enable_send"])
        self.assertTrue(accounts[0]["permissions"]["enable_move"])


class TrashOptionsTests(unittest.TestCase):
    def test_trash_folder_option_preserves_flags_and_rejects_credentials(self):
        from mailbox_options_test.permissions import account_options
        result = account_options({"password": "secret"}, {"enable_trash": True}, {"trash_folder": "Deleted Items"})
        self.assertTrue(result["enable_trash"])
        self.assertEqual(result["trash_folder"], "Deleted Items")
        self.assertNotIn("password", result)
        for submitted in [{"password": "secret"}, {"trash_folder": "A\r\nLOGOUT"}, {"trash_folder": 4}]:
            with self.assertRaises(ValueError):
                account_options({}, {}, submitted)
