"""Search filters and pagination without real mail accounts."""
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
        self.client.select.side_effect = [("NO", []), ("OK", [b"3"])]
        r = self.search(all_folders=True)
        self.assertEqual(r["total"], 3)
        self.assertEqual(r["errors"][0]["folder"], "Archive")
        self.assertTrue(r["partial"])
        self.assertTrue(all(m["folder"] == "INBOX" for m in r["messages"]))

    def test_multi_folder_uses_one_connection_and_batches_page(self):
        def query(command, *args):
            if command == "search":
                return "OK", [b"2 10 3"]
            self.assertEqual(args[0], b"10,3,2")
            self.assertIn("UID BODY.PEEK", args[1])
            return "OK", [(b"1 (UID 2 BODY[HEADER.FIELDS", b"Subject: two\r\n\r\n"),
                          (b"3 (UID 10 BODY[HEADER.FIELDS", b"Subject: ten\r\n\r\n"),
                          (b"2 (UID 3 BODY[HEADER.FIELDS", b"Subject: three\r\n\r\n")]
        self.client.uid.side_effect = query
        self.client.response.side_effect = [
            ("UIDVALIDITY", [b"123"]), ("UIDVALIDITY", [b"456"])]
        r = self.search(folders=["INBOX", "Archive"], limit=3)
        self.mailbox.assert_called_once_with(CFG)
        self.assertEqual(self.client.select.call_count, 2)
        self.assertTrue(all(c.kwargs == {"readonly": True}
                            for c in self.client.select.call_args_list))
        self.assertEqual(self.client.uid.call_count, 3)
        self.assertEqual(r["total"], 6)
        self.assertEqual(r["next_offset"], 3)
        self.assertFalse(r["partial"])
        self.assertEqual([(m["uid"], m["subject"], m["uidvalidity"]) for m in r["messages"]],
                         [("10", "ten", "123"), ("3", "three", "123"), ("2", "two", "123")])

    def test_missing_batch_header_falls_back_only_for_missing_uid(self):
        def query(command, *args):
            if command == "search":
                return "OK", [b"2 10 3"]
            if args[0] == b"10,3":
                return "OK", [(b"3 (UID 10 BODY[HEADER.FIELDS", b"Subject: ten\r\n\r\n")]
            self.assertEqual(args[0], b"3")
            return "NO", []
        self.client.uid.side_effect = query
        r = self.search(limit=2)
        self.assertEqual([m["uid"] for m in r["messages"]], ["10"])
        self.assertTrue(r["partial"])
        self.assertEqual(r["errors"], [{"folder": "INBOX", "uid": "3", "error": "Message header unavailable"}])
        self.assertEqual(r["next_offset"], 2)

    def test_reconnect_after_aborted_folder_selection(self):
        self.client.select.side_effect = [
            ("OK", [b"3"]), app.imaplib.IMAP4.abort("lost"), ("OK", [b"3"])]
        r = self.search(folders=["INBOX", "Archive"], limit=1)
        self.assertEqual(self.mailbox.call_count, 2)
        self.assertEqual(r["total"], 6)
        self.assertFalse(r["partial"])

    def test_search_bounds_header_fetch_and_rejects_truncated_headers(self):
        def query(command, *args):
            if command == "search":
                return "OK", [b"7 8"]
            self.assertIn(f"<0.{app.MAX_SEARCH_HEADER_BYTES}>", args[1])
            oversized = b"x" * app.MAX_SEARCH_HEADER_BYTES
            good = b"Subject: good\r\n\r\n"
            if args[0] == b"8,7":
                return "OK", [(b"2 (UID 8", oversized), (b"1 (UID 7", good)]
            self.assertEqual(args[0], b"8")
            return "OK", [(b"metadata", oversized)]
        self.client.uid.side_effect = query
        r = self.search(limit=2)
        self.assertEqual([msg["uid"] for msg in r["messages"]], ["7"])
        self.assertTrue(r["partial"])
        self.assertEqual(r["errors"][0]["uid"], "8")
        self.client.uid.reset_mock()
        r = self.search(limit=1)
        self.assertTrue(r["partial"])
        self.assertEqual(len(r["messages"]), 0)
        self.assertEqual(self.client.uid.call_count, 2)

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
