import sys
import types
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, patch

package = types.ModuleType("mailmcp_test")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/mailbox_mcp")]
sys.modules[package.__name__] = package
from mailmcp_test.client import AccountRouter, BridgeError, configuration
from mailmcp_test.mail import smtp_connection

class AccountsTests(unittest.IsolatedAsyncioTestCase):
    async def test_explicit_selection(self):
        router = AccountRouter()
        a, b = AsyncMock(), AsyncMock()
        a.permissions = {"enable_send": True}
        b.permissions = {"enable_send": False}
        router.accounts = {"a": ("a@example.org", True, a), "b": ("b@example.org", False, b)}
        result = await router.call("list_accounts", {})
        self.assertEqual(len(result["structuredContent"]["accounts"]), 2)
        await router.call("read_mail", {"account_id": "b", "uid": "1"})
        b.call.assert_awaited_once_with("read_mail", {"uid": "1"})
        a.call.assert_not_called()
        with self.assertRaises(BridgeError):
            await router.call("send_draft", {"draft_id": "1"})

    def test_custom_provider(self):
        cfg = configuration(dict(email="a@example.org", password="test", sent_folder="Sent",
                             enable_send=True, imap_host="imap.example.org", smtp_host="smtp.example.org",
                             smtp_port=587, smtp_security="starttls"))
        self.assertEqual(cfg["smtp_port"], 587)
        with patch("mailmcp_test.mail.smtplib.SMTP") as smtp:
            with smtp_connection(cfg):
                pass
            smtp.return_value.__enter__.return_value.starttls.assert_called_once()
