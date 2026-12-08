"""Contract tests against the installed Home Assistant version (CI)."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, Mock, PropertyMock, patch

HAS_HA = importlib.util.find_spec("homeassistant") is not None
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@unittest.skipUnless(HAS_HA, "Home Assistant is not installed")
class OptionsTests(unittest.IsolatedAsyncioTestCase):
    async def test_options_form_and_save_never_request_credentials(self):
        from custom_components.mailbox_mcp.config_flow import MailboxConfigFlow, MailboxOptionsFlow
        from custom_components.mailbox_mcp.permissions import PERMISSION_KEYS
        entry = types.SimpleNamespace(
            data={"email": "test@example.org", "password": "original-password", "enable_send": False},
            options={})
        original = deepcopy(entry.data)
        flow = MailboxConfigFlow.async_get_options_flow(entry)
        self.assertIsInstance(flow, MailboxOptionsFlow)
        flow.hass = types.SimpleNamespace(async_add_executor_job=AsyncMock())
        with patch.object(MailboxOptionsFlow, "config_entry", new_callable=PropertyMock, return_value=entry):
            with patch.object(flow, "async_show_form", side_effect=lambda **kw: kw):
                form = await flow.async_step_init()
                values = form["data_schema"]({})
                self.assertEqual(set(values), set(PERMISSION_KEYS) | {"trash_folder"})
                self.assertFalse(values["enable_send"])
                self.assertFalse(values["enable_move"])
            with patch.object(flow, "async_create_entry", side_effect=lambda **kw: kw):
                saved = await flow.async_step_init({**values, "enable_move": True, "trash_folder": "Deleted Items"})
                self.assertTrue(saved["data"]["enable_move"])
                self.assertEqual(saved["data"]["trash_folder"], "Deleted Items")
                self.assertNotIn("password", saved["data"])
        self.assertEqual(entry.data, original)
        flow.hass.async_add_executor_job.assert_not_awaited()

    async def test_setup_reload_and_account_unload_preserve_other_accounts(self):
        from custom_components import mailbox_mcp as integration
        flags = {}
        async def execute(fn, *args):
            return fn(*args)
        hass = types.SimpleNamespace(
            data={}, config=types.SimpleNamespace(path=lambda *args: "unused.sqlite3"),
            async_add_executor_job=AsyncMock(side_effect=execute),
            config_entries=types.SimpleNamespace(async_reload=AsyncMock()))
        entries = [types.SimpleNamespace(
            entry_id=str(i), options=flags if i == 0 else {},
            data={"email": f"test{i}@example.org", "password": "password", "sent_folder": "Sent", "enable_send": True},
            add_update_listener=Mock(return_value=Mock()), async_on_unload=Mock()) for i in range(2)]
        unregister_full = Mock()
        unregister_readonly = Mock()
        with patch.object(integration, "build_tools", return_value={}), patch.object(
            integration.ha_llm, "async_register_api", side_effect=[unregister_full, unregister_readonly],
        ) as register:
            for entry in entries:
                self.assertTrue(await integration.async_setup_entry(hass, entry))
            self.assertCountEqual(
                [call.args[1].id for call in register.call_args_list],
                ["mailbox_mcp", "mailbox_mcp_readonly"],
            )
            router, _ = hass.data["mailbox_mcp"]
            for call in register.call_args_list:
                self.assertIs(call.args[0], hass)
                self.assertIs(call.args[1].client, router)
                self.assertTrue(call.args[1].requires_admin)
            entries[0].add_update_listener.assert_called_once_with(integration.async_options_updated)
            flags["enable_send"] = False
            self.assertFalse(router.accounts["0"][2].permissions["enable_send"])
            self.assertTrue(router.accounts["1"][2].permissions["enable_send"])
            await integration.async_options_updated(hass, entries[0])
            hass.config_entries.async_reload.assert_awaited_once_with("0")
            await integration.async_unload_entry(hass, entries[0])
            unregister_full.assert_not_called()
            unregister_readonly.assert_not_called()
            self.assertTrue(await integration.async_unload_entry(hass, entries[1]))
            unregister_full.assert_called_once_with()
            unregister_readonly.assert_called_once_with()
            self.assertNotIn("mailbox_mcp", hass.data)
