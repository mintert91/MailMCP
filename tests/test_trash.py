"""Trash resolution and separate permission safety."""
import test_move
import unittest
from test_mail import app
from unittest.mock import patch


class TrashTests(unittest.TestCase):
    def setUp(self):
        test_move.MoveTests.setUp(self)
        self.cfg.update(enable_move=False, enable_trash=True, trash_folder='Trash')

    def trash(self, **kw):
        return self.tools['trash_mail'](**{'uid': '7', 'uidvalidity': '123', 'folder': 'INBOX', **kw})

    def test_explicit_folder_and_independent_permission(self):
        self.assertEqual(self.trash()['status'], 'moved')
        self.assertFalse(self.cfg['enable_move'])
        self.assertEqual(self.client.uid.call_args.args, ('MOVE', '7', '"Trash"'))

    def test_trash_denied_even_with_general_move_permission(self):
        self.cfg.update(enable_move=True, enable_trash=False)
        with self.assertRaises(ValueError):
            self.trash()
        self.mailbox.assert_not_called()

    def test_detect_special_use_trash(self):
        self.cfg['trash_folder'] = ''
        self.client.list.return_value = ('OK', [b'(\\HasNoChildren) "/" "Archive"', b'(\\Trash) "/" "Deleted Items"'])
        self.assertEqual(self.trash()['destination'], 'Deleted Items')

    def test_missing_ambiguous_or_noselect_trash_never_mutates(self):
        self.cfg['trash_folder'] = ''
        for rows in [[b'(\\HasNoChildren) "/" "Trash"'], [b'(\\Trash) "/" "A"', b'(\\Trash) "/" "B"'], [b'(\\Trash \\Noselect) "/" "Trash"']]:
            self.client.list.return_value = ('OK', rows)
            with self.assertRaises(ValueError):
                self.trash()
        self.client.uid.assert_not_called()

    def test_already_in_trash_never_mutates(self):
        with self.assertRaises(ValueError):
            self.trash(folder='Trash')
        self.mailbox.assert_not_called()

    def test_stale_trash_identifier_never_mutates(self):
        with self.assertRaises(ValueError):
            self.trash(uidvalidity='124')
        self.client.uid.assert_not_called()

    def test_unknown_trash_is_not_retried(self):
        self.client.uid.side_effect = [('OK', [b'7']), OSError('lost')]
        result = self.trash()
        self.assertEqual(result['status'], 'unknown')
        self.assertFalse(result['retry'])
        self.assertEqual(self.client.uid.call_count, 2)
