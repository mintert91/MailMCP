"""Move safety tests: mock IMAP only, never connect to a real mailbox."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from test_mail import app, CFG


class MoveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = {**CFG, 'enable_move': True}
        # These tests cover the IMAP protocol after the independent gate.
        approval = patch.object(app, "authorize_imap_action", return_value=None)
        approval.start()
        self.addCleanup(approval.stop)
        self.tools = app.build_tools(self.cfg, Path(self.tmp.name) / 'drafts.db')
        self.mock = patch.object(app, 'mailbox')
        self.mailbox = self.mock.start()
        self.addCleanup(self.mock.stop)
        self.client = self.mailbox.return_value.__enter__.return_value
        self.client.response.return_value = ('UIDVALIDITY', [b'123'])
        self.client.capability.return_value = ('OK', [b'IMAP4rev1 MOVE UIDPLUS'])
        self.client.uid.side_effect = [('OK', [b'7']), ('OK', [])]

    def move(self, **kw):
        return self.tools['move_mail'](**{'uid': '7', 'uidvalidity': '123', 'folder': 'INBOX', 'destination': 'Archive', **kw})

    def test_move_uses_only_target_uid_and_never_expunge(self):
        result = self.move()
        self.assertEqual(result['status'], 'moved')
        self.mailbox.assert_called_once_with(self.cfg, 'INBOX', readonly=False)
        self.assertEqual([x.args for x in self.client.uid.call_args_list], [('search', None, 'UID', '7'), ('MOVE', '7', '"Archive"')])
        self.client.expunge.assert_not_called()
        self.client.close.assert_not_called()

    def test_permission_denial_precedes_connection(self):
        self.cfg['enable_move'] = False
        with self.assertRaises(ValueError):
            self.move()
        self.mailbox.assert_not_called()

    def test_stale_uidvalidity_precedes_any_uid_command(self):
        with self.assertRaises(ValueError):
            self.move(uidvalidity='124')
        self.client.uid.assert_not_called()

    def test_unsupported_server_never_copies_or_deletes(self):
        self.client.capability.return_value = ('OK', [b'IMAP4rev1 UIDPLUS'])
        with self.assertRaises(ValueError):
            self.move()
        self.client.uid.assert_not_called()

    def test_missing_message_never_mutates(self):
        self.client.uid.side_effect = [('OK', [b''])]
        self.assertEqual(self.move()['status'], 'not_found')
        self.assertEqual(self.client.uid.call_count, 1)

    def test_server_rejection_does_not_fall_back(self):
        self.client.uid.side_effect = [('OK', [b'7']), ('NO', [b'TRYCREATE'])]
        self.assertEqual(self.move()['status'], 'unconfirmed')
        self.assertEqual(self.client.uid.call_count, 2)

    def test_disconnect_is_unknown_without_retry(self):
        self.client.uid.side_effect = [('OK', [b'7']), app.imaplib.IMAP4.abort('lost response')]
        result = self.move()
        self.assertEqual(result['status'], 'unknown')
        self.assertFalse(result['retry'])
        self.assertEqual(self.client.uid.call_count, 2)

    def test_invalid_identifiers_and_folder_injection_precede_connection(self):
        for kw in [{'uid': '7:*'}, {'uid': '0'}, {'uid': '4294967296'}, {'uid': '７'}, {'uidvalidity': '0'}, {'destination': 'Archive\r\nLOGOUT'}, {'destination': 'INBOX'}, {'destination': ''}]:
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                self.move(**kw)
        self.mailbox.assert_not_called()

    def test_readonly_default_and_write_selection(self):
        # Exercise the actual context manager to ensure logout never uses CLOSE.
        self.mock.stop()
        for readonly in [True, False]:
            with patch.object(app.imaplib, 'IMAP4_SSL') as factory:
                client = factory.return_value
                client.select.return_value = ('OK', [b'1'])
                with app.mailbox(self.cfg, 'INBOX', readonly=readonly):
                    pass
                client.select.assert_called_once_with('"INBOX"', readonly=readonly)
                client.logout.assert_called_once()
                client.close.assert_not_called()
                client.expunge.assert_not_called()
