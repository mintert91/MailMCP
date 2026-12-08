"""Read/unread mutations preserve unrelated IMAP flags."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from test_mail import app, CFG


class ReadStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = {**CFG, 'enable_mark_read': True}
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
        self.flags = {b'\\Answered', b'\\Flagged', b'custom'}
        self.client.uid.side_effect = self.execute

    def execute(self, command, *args):
        if command == 'search':
            return 'OK', [b'7']
        if command == 'store':
            self.assertEqual(args[0], '7')
            self.assertEqual(args[2], r'(\Seen)')
            if args[1] == '+FLAGS.SILENT':
                self.flags.add(b'\\Seen')
            elif args[1] == '-FLAGS.SILENT':
                self.flags.discard(b'\\Seen')
            else:
                self.fail('Must never replace flags')
            return 'OK', []
        self.assertEqual((command, args), ('fetch', ('7', '(UID FLAGS)')))
        return 'OK', [b'1 (UID 7 FLAGS (' + b' '.join(sorted(self.flags)) + b'))']

    def mark(self, **kw):
        return self.tools['mark_mail_read'](**{'uid': '7', 'uidvalidity': '123', 'folder': 'INBOX', 'read': True, **kw})

    def test_read_unread_and_repeated_requests_preserve_other_flags(self):
        original = set(self.flags)
        for read in [True, True, False, False]:
            result = self.mark(read=read)
            self.assertEqual(result['status'], 'updated')
            self.assertEqual(result['read'], read)
            self.assertEqual(self.flags - {b'\\Seen'}, original)
        self.mailbox.assert_called_with(self.cfg, 'INBOX', readonly=False)
        self.client.expunge.assert_not_called()

    def test_permission_denied_before_connection(self):
        self.cfg['enable_mark_read'] = False
        with self.assertRaises(ValueError):
            self.mark()
        self.mailbox.assert_not_called()

    def test_stale_identifier_never_mutates(self):
        with self.assertRaises(ValueError):
            self.mark(uidvalidity='124')
        self.client.uid.assert_not_called()

    def test_invalid_inputs_never_connect(self):
        for kw in [{'uid': '1:*'}, {'uid': '７'}, {'uidvalidity': '0'}, {'uid': '4294967296'}, {'folder': 'INBOX\r\nLOGOUT'}, {'folder': ''}, {'read': 'false'}, {'read': 1}]:
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                self.mark(**kw)
        self.mailbox.assert_not_called()

    def test_missing_message_never_mutates(self):
        self.client.uid.side_effect = [('OK', [b''])]
        self.assertEqual(self.mark()['status'], 'not_found')
        self.assertEqual(self.client.uid.call_count, 1)

    def test_rejected_store_does_not_claim_success(self):
        self.client.uid.side_effect = [('OK', [b'7']), ('NO', [b'denied'])]
        self.assertEqual(self.mark()['status'], 'unconfirmed')
        self.assertEqual(self.client.uid.call_count, 2)

    def test_disconnect_never_retries(self):
        self.client.uid.side_effect = [('OK', [b'7']), OSError('lost')]
        result = self.mark()
        self.assertEqual(result['status'], 'unknown')
        self.assertFalse(result['retry'])
        self.assertEqual(self.client.uid.call_count, 2)

    def test_confirmation_must_match_uid_and_desired_state(self):
        for data in [[b'1 (UID 8 FLAGS (\\Seen))'], [None], [b'1 (UID 7 FLAGS ())']]:
            self.client.uid.side_effect = [('OK', [b'7']), ('OK', []), ('OK', data)]
            self.assertEqual(self.mark()['status'], 'unconfirmed')

    def test_permission_isolated_across_accounts(self):
        import asyncio
        import types
        from unittest.mock import AsyncMock
        from mailbox_options_test.client import AccountRouter, MailboxClient, BridgeError
        async def execute(fn):
            return fn()
        hass = types.SimpleNamespace(async_add_executor_job=AsyncMock(side_effect=execute))
        router = AccountRouter()
        for key, enabled in [('a', False), ('b', True)]:
            cfg = {**self.cfg, 'enable_mark_read': enabled}
            tools = app.build_tools(cfg, Path(self.tmp.name) / (key + '.db'))
            router.accounts[key] = (key + '@example.org', True, MailboxClient(hass, tools, lambda enabled=enabled: {'enable_mark_read': enabled}))
        args = {'uid': '7', 'uidvalidity': '123', 'folder': 'INBOX', 'read': True}
        with self.assertRaises(BridgeError):
            asyncio.run(router.call('mark_mail_read', {**args, 'account_id': 'a'}))
        self.mailbox.assert_not_called()
        self.assertEqual(asyncio.run(router.call('mark_mail_read', {**args, 'account_id': 'b'}))['structuredContent']['status'], 'updated')
