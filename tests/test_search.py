"""Search filters and pagination without real mail accounts."""
from contextlib import contextmanager
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from test_mail import app, CFG


class SearchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tools = app.build_tools(CFG, Path(tmp.name) / "drafts.db")
        self.client = MagicMock()
        self.client.response.return_value = ("UIDVALIDITY", [b"123"])
        self.client.capability.return_value = ("OK", [b"IMAP4rev1"])
        self.client.select.return_value = ("OK", [b"3"])
        self.client.enable.return_value = ("OK", [b"UTF8=ACCEPT"])
        self.client.uid.side_effect = self.query
        self.mock = patch.object(app, "mailbox")
        self.mailbox = self.mock.start()
        self.addCleanup(self.mock.stop)
        self.mailbox.return_value.__enter__.return_value = self.client

    def query(self, command, *args):
        if command == "search":
            return "OK", [b"2 10 3"]
        self.assertEqual(command, "fetch")
        self.assertIn("BODY.PEEK", args[1])
        return "OK", [(b"metadata", b"Subject: test\r\n\r\n")]

    def search(self, **kw):
        return self.tools["search_mail"](**kw)

    def test_unicode_combined_filters(self):
        r = self.search(subject="Grüße", recipient="to@example.org", cc="cc@example.org",
                        since="2026-01-01", before="2026-02-01", read_state="read", limit=1)
        self.assertFalse(r["partial"])
        self.assertEqual(r["messages"][0]["uid"], "10")
        args = self.client.uid.call_args_list[0].args
        self.assertEqual(args[:3], ("search", "CHARSET", "UTF-8"))
        self.assertEqual(self.client.literal, "Grüße".encode("utf-8"))
        for token in ["SUBJECT", "TO", "CC", "01-Jan-2026", "01-Feb-2026", "SEEN"]:
            self.assertIn(token, args)
        self.client.select.assert_called_once_with('"INBOX"', readonly=True)

    def test_multiple_unicode_filters_intersect(self):
        calls = []
        def query(command, *args):
            if command == "search":
                calls.append(self.client.literal)
                return "OK", [b"2 3" if args[-1] == "TEXT" else b"3 10"]
            return "OK", [(b"metadata", b"Subject: test\r\n\r\n")]
        self.client.uid.side_effect = query
        result = self.search(text="Überweisung", subject="Grüße")
        self.assertEqual(calls, ["Überweisung".encode(), "Grüße".encode()])
        self.assertEqual([m["uid"] for m in result["messages"]], ["3"])

    def test_utf8_accept(self):
        self.client.capability.return_value = ("OK", [b"IMAP4rev1 ENABLE UTF8=ACCEPT"])
        self.search(text="ä")
        self.client.enable.assert_called_once_with("UTF8=ACCEPT")
        self.assertNotIn("CHARSET", self.client.uid.call_args_list[0].args)

    def test_utf8_unsupported(self):
        self.client.uid.side_effect = None
        self.client.uid.return_value = ("NO", [b"BADCHARSET"])
        r = self.search(text="ä")
        self.assertTrue(r["partial"])
        self.assertIn("UTF-8", r["errors"][0]["error"])

    def test_pagination_across_folders(self):
        r = self.search(folders=["INBOX", "Archive"], limit=4)
        self.assertEqual(r["total"], 6)
        self.assertEqual(r["next_offset"], 4)
        self.assertEqual([(m["folder"], m["uid"]) for m in r["messages"]],
                         [("INBOX", "10"), ("INBOX", "3"), ("INBOX", "2"), ("Archive", "10")])
        r = self.search(folders=["INBOX", "Archive"], offset=4, limit=4)
        self.assertEqual([m["uid"] for m in r["messages"]], ["3", "2"])
        self.assertIsNone(r["next_offset"])

    def test_all_folders_and_failure(self):
        self.client.list.return_value = ("OK", [b'(\\Noselect) "/" "Parent"', b'() "/" "INBOX"', b'() "/" "Archive"'])
        @contextmanager
        def open_folder(cfg, folder=None):
            if folder == "Archive":
                raise OSError()
            yield self.client
        self.mailbox.side_effect = open_folder
        r = self.search(all_folders=True)
        self.assertEqual(r["total"], 3)
        self.assertEqual(r["errors"][0]["folder"], "Archive")
        self.assertTrue(r["partial"])
        self.assertTrue(all(m["folder"] == "INBOX" for m in r["messages"]))

    def test_validation_before_connection(self):
        for args in [{"since": "2026-02-30"}, {"since": "2026-02-01", "before": "2026-02-01"},
                     {"unread_only": True, "read_state": "read"}, {"text": "foo\r\nALL"},
                     {"offset": -1}, {"folders": []}, {"folders": ["INBOX"], "all_folders": True}]:
            with self.assertRaises(app.SearchError):
                self.search(**args)
        self.mailbox.assert_not_called()

    def test_account_routing(self):
        import asyncio
        from unittest.mock import AsyncMock
        from mailbox_options_test.client import AccountRouter
        router = AccountRouter()
        first, second = AsyncMock(), AsyncMock()
        second.call.return_value = {"structuredContent": {"messages": [{"uid": "7", "folder": "INBOX", "uidvalidity": "123"}]}}
        router.accounts = {"a": ("a@example.org", False, first), "b": ("b@example.org", False, second)}
        result = asyncio.run(router.call("search_mail", {"account_id": "b", "text": "invoice"}))
        first.call.assert_not_called()
        second.call.assert_awaited_once_with("search_mail", {"text": "invoice"})
        self.assertEqual(result["structuredContent"]["messages"][0]["account_id"], "b")
