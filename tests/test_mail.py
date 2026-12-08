import asyncio
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components/mailbox_mcp"))
name = "mailbox_core_test"
pkg = types.ModuleType(name)
pkg.__path__ = [sys.path[0]]
sys.modules[name] = pkg
from mailbox_core_test import mail as app
from mailbox_core_test.approval import signing_bytes
import base64
import time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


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
        self.key = Ed25519PrivateKey.generate()
        public = Path(self.tmp.name) / "approval.pub"
        public.write_text(self.key.public_key().public_bytes_raw().hex())
        self.cfg = {**CFG, "approval_scope": "account-entry", "approval_key_path": str(public)}
        self.tools = app.build_tools(self.cfg, Path(self.tmp.name) / "drafts.db")

    def approval(self, draft, *, request=None, issued=None, key=None):
        issued = int(time.time()) if issued is None else issued
        request = draft["approval_request"] if request is None else request
        signature = (key or self.key).sign(signing_bytes(request, issued))
        return f"{issued}." + base64.urlsafe_b64encode(signature).decode().rstrip("=")

    def test_denies_legacy_expired_wrong_key_or_modified_message(self):
        draft = self.tools["create_draft"](["a@example.org"], "Subject", "Body")
        request = draft["approval_request"]
        tests = ["SEND", "", self.approval(draft, issued=int(time.time()) - 301),
                 self.approval(draft, issued=int(time.time()) + 15),
                 self.approval(draft, key=Ed25519PrivateKey.generate()),
                 self.approval(draft, request={**request, "account": "other"}),
                 self.approval(draft, request={**request, "draft_id": "other"}),
                 self.approval(draft, request={**request, "message": {**request["message"], "bcc": ["b@example.org"]}})]
        with patch.object(app, "smtp_connection") as smtp:
            for token in tests:
                with self.assertRaises(ValueError):
                    self.tools["send_draft"](draft["draft_id"], token)
            smtp.assert_not_called()

    def test_missing_approval_key_fails_closed_even_when_sending_enabled(self):
        draft = self.tools["create_draft"](["a@example.org"], "Subject", "Body")
        Path(self.cfg["approval_key_path"]).unlink()
        with patch.object(app, "smtp_connection") as smtp:
            with self.assertRaises(ValueError):
                self.tools["send_draft"](draft["draft_id"], self.approval(draft))
            smtp.assert_not_called()

    def test_two_concurrent_approved_calls_make_only_one_smtp_attempt(self):
        from concurrent.futures import ThreadPoolExecutor
        draft = self.tools["create_draft"](["a@example.org"], "Subject", "Body")
        token = self.approval(draft)
        with patch.object(app, "smtp_connection") as smtp, patch.object(app, "mailbox"):
            smtp.return_value.__enter__.return_value.send_message.return_value = {}
            with ThreadPoolExecutor(max_workers=2) as pool:
                calls = [pool.submit(self.tools["send_draft"], draft["draft_id"], token)
                         for _ in range(2)]
                statuses = [call.result()["status"] for call in calls]
            self.assertIn("sent", statuses)
            smtp.assert_called_once()

    def test_all_imap_mutations_require_exact_one_time_approval(self):
        self.cfg.update(enable_move=True, enable_trash=True, enable_mark_read=True, trash_folder="Trash")
        common = {"uid": "7", "uidvalidity": "123", "folder": "INBOX"}
        scenarios = [("move_mail", {"destination": "Archive"}, "MOVE"),
                     ("trash_mail", {}, "MOVE"), ("mark_mail_read", {"read": True}, "store")]
        for operation, extra, command in scenarios:
            with self.subTest(operation=operation), patch.object(app, "mailbox") as imap:
                tool = self.tools[operation]
                params = {**common, **extra}
                review = tool(**params)
                self.assertEqual(review["status"], "approval_required")
                imap.assert_not_called()
                token = self.approval(review)
                kwargs = {"approval_id": review["approval_id"], "confirmation": token}
                with self.assertRaises(ValueError):
                    tool(**{**params, "uid": "8"}, **kwargs)
                with self.assertRaises(ValueError):
                    tool(**params, **{**kwargs, "confirmation": "SEND"})
                if operation == "trash_mail":
                    self.cfg["trash_folder"] = "Changed"
                    with self.assertRaises(ValueError):
                        tool(**params, **kwargs)
                    self.cfg["trash_folder"] = "Trash"
                imap.assert_not_called()
                client = imap.return_value.__enter__.return_value
                client.response.return_value = ("UIDVALIDITY", [b"123"])
                client.capability.return_value = ("OK", [b"MOVE"])
                def exchange(name, *args):
                    if name == "search":
                        return "OK", [b"7"]
                    if name == "fetch":
                        return "OK", [b"1 (UID 7 FLAGS (\\Seen))"]
                    return "OK", []
                client.uid.side_effect = exchange
                self.assertIn(tool(**params, **kwargs)["status"], ("moved", "updated"))
                self.assertEqual(tool(**params, **kwargs)["status"], "approval_already_used")
                self.assertEqual(sum(call.args[0] == command for call in client.uid.call_args_list), 1)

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
            result = self.tools["send_draft"](draft["draft_id"], self.approval(draft))
            again = self.tools["send_draft"](draft["draft_id"], self.approval(draft))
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
            self.assertEqual(self.tools["send_draft"](draft["draft_id"], self.approval(draft))["status"], "unknown")
            self.tools["send_draft"](draft["draft_id"], self.approval(draft))
            smtp.send_message.assert_called_once()

    def test_failed_sent_copy_does_not_resend(self):
        draft = self.tools["create_draft"](["a@example.org"], "Hello", "Test")
        with patch.object(app.smtplib, "SMTP_SSL") as factory, patch.object(app, "mailbox", side_effect=OSError):
            smtp = factory.return_value.__enter__.return_value
            smtp.send_message.return_value = {}
            result = self.tools["send_draft"](draft["draft_id"], self.approval(draft))
            self.assertEqual(result["status"], "sent")
            self.assertFalse(result["sent_copy"])
            self.tools["send_draft"](draft["draft_id"], self.approval(draft))
            smtp.send_message.assert_called_once()

    def test_partial_delivery(self):
        draft = self.tools["create_draft"](["a@example.org", "b@example.org"], "Hello", "Test")
        with patch.object(app.smtplib, "SMTP_SSL") as factory, patch.object(app, "mailbox") as imap:
            factory.return_value.__enter__.return_value.send_message.return_value = {"b@example.org": (550, b"refused")}
            imap.return_value.__enter__.return_value.append.return_value = ("OK", [])
            result = self.tools["send_draft"](draft["draft_id"], self.approval(draft))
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
            client.select.return_value = ("OK", [b"2"])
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
        app.Drafts(path).claim(draft["draft_id"], lambda payload: True)
        payload, state = app.Drafts(path).claim(draft["draft_id"], lambda payload: True)
        self.assertIsNone(payload)
        self.assertEqual(state["status"], "sending")

