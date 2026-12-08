"""Regression coverage for package-level submodule name collisions."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

class SetupTests(unittest.IsolatedAsyncioTestCase):
    async def test_setup_and_unload_two_accounts(self):
        source = Path(__file__).resolve().parents[1] / "custom_components/mailbox_mcp/__init__.py"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "__init__.py").write_text(source.read_text())
            (root / "permissions.py").write_text((source.parent / "permissions.py").read_text())
            (root / "const.py").write_text('DOMAIN = "mailbox_mcp"\n')
            (root / "llm.py").write_text("class MailboxAPI:\n    def __init__(self, **kwargs):\n        self.__dict__.update(kwargs)\n")
            (root / "mail.py").write_text("def build_tools(*args):\n    return {}\n")
            (root / "client.py").write_text(
                "def configuration(data):\n    return data\n"
                "class MailboxClient:\n    def __init__(self, *args):\n        pass\n"
                "class AccountRouter:\n    def __init__(self):\n        self.accounts = {}\n")
            unregister = Mock()
            register = Mock(return_value=unregister)
            ha = types.ModuleType("homeassistant")
            helpers = types.ModuleType("homeassistant.helpers")
            helpers.llm = types.SimpleNamespace(async_register_api=register)
            exceptions = types.ModuleType("homeassistant.exceptions")
            exceptions.ConfigEntryNotReady = RuntimeError
            modules = {"homeassistant": ha, "homeassistant.helpers": helpers,
                       "homeassistant.exceptions": exceptions}
            name = "_mailmcp_setup_regression"
            with patch.dict(sys.modules, modules):
                spec = importlib.util.spec_from_file_location(name, root / "__init__.py",
                                                              submodule_search_locations=[str(root)])
                integration = importlib.util.module_from_spec(spec)
                sys.modules[name] = integration
                try:
                    spec.loader.exec_module(integration)
                    # Python really binds the local submodule to the package here.
                    self.assertEqual(integration.llm.__name__, name + ".llm")
                    hass = types.SimpleNamespace(data={}, config=types.SimpleNamespace(path=lambda *parts: str(root / "drafts.db")))
                    async def execute(fn, *args):
                        return fn(*args)
                    hass.async_add_executor_job = execute
                    entries = [types.SimpleNamespace(entry_id=str(i), data={"email": "test@example.org", "enable_send": True}, options={}, add_update_listener=Mock(return_value=Mock()), async_on_unload=Mock()) for i in range(2)]
                    for entry in entries:
                        self.assertTrue(await integration.async_setup_entry(hass, entry))
                    self.assertEqual(register.call_count, 2)
                    self.assertEqual({c.args[1].id for c in register.call_args_list},
                                     {"mailbox_mcp", "mailbox_mcp_readonly"})
                    self.assertEqual(len(hass.data["mailbox_mcp"][0].accounts), 2)
                    await integration.async_unload_entry(hass, entries[0])
                    unregister.assert_not_called()
                    await integration.async_unload_entry(hass, entries[1])
                    self.assertEqual(unregister.call_count, 2)
                    self.assertNotIn("mailbox_mcp", hass.data)
                finally:
                    for key in list(sys.modules):
                        if key == name or key.startswith(name + "."):
                            del sys.modules[key]
