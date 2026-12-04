import asyncio
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app


CFG = {"email": "me@example.org", "password": "secret", "api_token": "a" * 40,
       "imap_host": "imap.mailbox.org", "imap_port": 993,
       "smtp_host": "smtp.mailbox.org", "smtp_port": 465,
       "sent_folder": "Sent", "enable_send": True}


class FakeMCP:
    def __init__(self, *args, **kwargs):
        self.tools = {}

    def tool(self, **kwargs):
        def register(fn):
            self.tools[fn.__name__] = fn
            return fn
        return register


class MailTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        modules = {"mcp.server.fastmcp": types.SimpleNamespace(FastMCP=FakeMCP),
                   "mcp.types": types.SimpleNamespace(ToolAnnotations=lambda **kw: kw)}
        with patch.dict(sys.modules, modules):
            self.server = app.build_server(CFG.copy(), Path(self.tmp.name) / "drafts.db")
        self.tools = self.server.tools

    def test_header_injection_rejected(self):
        for address in ["ok@example.org\r\nBcc: other@example.org", "a@example.org,b@example.org"]:
            with self.assertRaises(ValueError):
                self.tools["create_draft"]([address], "subject", "body")
        with self.assertRaises(ValueError):
            self.tools["create_draft"](["a@example.org"], "subject\nBcc: x", "body")
        with self.assertRaises(ValueError):
            app.quoted("INBOX\r\nLOGOUT")

    def test_draft_does_not_send(self):
        with patch.object(app.smtplib, "SMTP_SSL") as smtp:
            draft = self.tools["create_draft"](["a@example.org"], "Hallo", "Grüße")
            self.assertEqual(draft["body"], "Grüße")
            smtp.assert_not_called()

    def test_send_bcc_and_duplicate_delivery(self):
        draft = self.tools["create_draft"](["a@example.org"], "Hallo", "Grüße", bcc=["hidden@example.org"])
        with patch.object(app.smtplib, "SMTP_SSL") as factory, patch.object(app, "mailbox") as imap:
            smtp = factory.return_value.__enter__.return_value
            transmitted = []
            def deliver(message, **kwargs):
                transmitted.append(message.as_bytes())
                return {}
            smtp.send_message.side_effect = deliver
            imap.return_value.__enter__.return_value.append.return_value = ("OK", [])
            result = self.tools["send_draft"](draft["draft_id"], "SEND")
            again = self.tools["send_draft"](draft["draft_id"], "SEND")
            self.assertEqual(result["status"], "sent")
            self.assertTrue(result["sent_copy"])
            self.assertEqual(again["status"], "sent")
            smtp.send_message.assert_called_once()
            self.assertNotIn(b"Bcc:", transmitted[0])
            self.assertIn("hidden@example.org", smtp.send_message.call_args.kwargs["to_addrs"])
            self.assertIn("Bcc: hidden@example.org", imap.return_value.__enter__.return_value.append.call_args.args[3].decode())

    def test_unknown_delivery_is_never_retried(self):
        draft = self.tools["create_draft"](["a@example.org"], "Hello", "Test")
        with patch.object(app.smtplib, "SMTP_SSL") as factory:
            smtp = factory.return_value.__enter__.return_value
            smtp.send_message.side_effect = OSError("connection lost after DATA")
            self.assertEqual(self.tools["send_draft"](draft["draft_id"], "SEND")["status"], "unknown")
            self.tools["send_draft"](draft["draft_id"], "SEND")
            smtp.send_message.assert_called_once()

    def test_failed_sent_copy_does_not_resend(self):
        draft = self.tools["create_draft"](["a@example.org"], "Hello", "Test")
        with patch.object(app.smtplib, "SMTP_SSL") as factory, patch.object(app, "mailbox", side_effect=OSError):
            smtp = factory.return_value.__enter__.return_value
            smtp.send_message.return_value = {}
            result = self.tools["send_draft"](draft["draft_id"], "SEND")
            self.assertEqual(result["status"], "sent")
            self.assertFalse(result["sent_copy"])
            self.tools["send_draft"](draft["draft_id"], "SEND")
            smtp.send_message.assert_called_once()

    def test_partial_delivery(self):
        draft = self.tools["create_draft"](["a@example.org", "b@example.org"], "Hello", "Test")
        with patch.object(app.smtplib, "SMTP_SSL") as factory, patch.object(app, "mailbox") as imap:
            factory.return_value.__enter__.return_value.send_message.return_value = {"b@example.org": (550, b"refused")}
            imap.return_value.__enter__.return_value.append.return_value = ("OK", [])
            result = self.tools["send_draft"](draft["draft_id"], "SEND")
            self.assertEqual(result["status"], "partial")
            self.assertEqual(result["refused_recipients"], ["b@example.org"])

    def test_read_uidvalidity_and_size_guards(self):
        with patch.object(app, "mailbox") as imap:
            client = imap.return_value.__enter__.return_value
            client.response.return_value = ("UIDVALIDITY", [b"123"])
            with self.assertRaises(ValueError):
                self.tools["read_mail"]("1", "122")
            client.uid.return_value = ("OK", [b"1 (RFC822.SIZE 99999999)"])
            with self.assertRaises(ValueError):
                self.tools["read_mail"]("1", "123")
            self.assertEqual(client.uid.call_count, 1)

    def test_search_and_read_use_peek(self):
        raw = b"Subject: Test\r\nFrom: a@example.org\r\nContent-Type: text/plain\r\n\r\nHello"
        with patch.object(app, "mailbox") as imap:
            client = imap.return_value.__enter__.return_value
            client.response.return_value = ("UIDVALIDITY", [b"123"])
            client.uid.side_effect = [("OK", [b"7 8"]), ("OK", [(b"metadata", raw)]),
                                      ("OK", [b"8 (RFC822.SIZE 100)"]), ("OK", [(b"metadata", raw)])]
            result = self.tools["search_mail"](limit=1)
            self.assertEqual(result["total"], 2)
            self.assertEqual(result["messages"][0]["uid"], "8")
            read = self.tools["read_mail"]("8", "123")
            self.assertEqual(read["body"], "Hello")
            self.assertIn("BODY.PEEK", client.uid.call_args_list[1].args[2])
            self.assertIn("BODY.PEEK", client.uid.call_args_list[3].args[2])

    def test_draft_claim_survives_restart(self):
        path = Path(self.tmp.name) / "persistent.db"
        draft = app.Drafts(path).create({"body": "test"})
        app.Drafts(path).claim(draft["draft_id"])
        payload, state = app.Drafts(path).claim(draft["draft_id"])
        self.assertIsNone(payload)
        self.assertEqual(state["status"], "sending")

    def test_configuration_rejects_short_token(self):
        path = Path(self.tmp.name) / "options.json"
        path.write_text(json.dumps({**CFG, "api_token": "short"}))
        with patch.dict("os.environ", {"MAILBOX_OPTIONS": str(path)}):
            with self.assertRaises(ValueError):
                app.load_config()


@unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP SDK not installed")
class SDKTests(unittest.TestCase):
    def test_real_sdk_and_http_auth(self):
        from starlette.testclient import TestClient
        with tempfile.TemporaryDirectory() as tmp:
            server = app.build_server(CFG, Path(tmp) / "drafts.db")
            tools = asyncio.run(server.list_tools())
            self.assertEqual({t.name for t in tools}, {"list_folders", "search_mail", "read_mail", "create_draft", "send_draft"})
            web = server.streamable_http_app()
            web.add_middleware(app.BearerAuth, token=CFG["api_token"])
            with TestClient(web) as client:
                self.assertEqual(client.post("/mcp", json={}).status_code, 401)
                headers = {"Authorization": "Bearer " + CFG["api_token"], "Accept": "application/json, text/event-stream"}
                response = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1,
                    "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"}}})
                self.assertEqual(response.status_code, 200)
                self.assertIn("serverInfo", response.json()["result"])


if __name__ == "__main__":
    unittest.main()
