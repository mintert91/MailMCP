"""Attachment selection, permissions, bounds and PDF extraction."""
import base64
from email.message import EmailMessage
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from test_mail import app, CFG


class AttachmentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg = {**CFG, "enable_attachments": True}
        self.tools = app.build_tools(self.cfg, Path(tmp.name) / "drafts.db")
        self.msg = EmailMessage()
        self.msg.set_content("Body")
        self.msg.add_attachment("Grüße", filename="Übersicht.txt")
        self.msg.add_attachment(b"x" * 50000, maintype="application", subtype="octet-stream", filename="data.bin")
        self.mock = patch.object(app, "mailbox")
        self.mailbox = self.mock.start()
        self.addCleanup(self.mock.stop)
        self.client = self.mailbox.return_value.__enter__.return_value
        self.client.response.return_value = ("UIDVALIDITY", [b"123"])
        self.client.uid.side_effect = self.fetch

    def fetch(self, command, uid, query):
        self.assertEqual((command, uid), ("fetch", "7"))
        raw = self.msg.as_bytes()
        if query == "(RFC822.SIZE)":
            return "OK", [f"1 (RFC822.SIZE {len(raw)})".encode()]
        self.assertIn("BODY.PEEK", query)
        return "OK", [(b"metadata", raw)]

    def read(self, **kw):
        return self.tools["read_attachment"](**{"uid": "7", "uidvalidity": "123", "folder": "INBOX", "part_id": "2", **kw})

    def test_metadata_and_text(self):
        mail = self.tools["read_mail"]("7", "123")
        self.assertEqual([x["part_id"] for x in mail["attachments"]], ["2", "3"])
        self.assertEqual(mail["attachments"][0]["filename"], "Übersicht.txt")
        self.assertEqual(self.read()["text"].strip(), "Grüße")
        self.mailbox.assert_called_with(self.cfg, "INBOX")

    def test_raw_chunks_round_trip(self):
        self.assertEqual(self.read(part_id="3")["status"], "unsupported_format")
        first = self.read(part_id="3", mode="raw")
        second = self.read(part_id="3", mode="raw", offset=first["next_offset"])
        self.assertEqual(base64.b64decode(first["data"]) + base64.b64decode(second["data"]), b"x" * 50000)
        self.assertIsNone(second["next_offset"])

    def test_invalid_id_and_disabled_permission(self):
        with self.assertRaises(ValueError):
            self.read(part_id="1:*")
        self.cfg["enable_attachments"] = False
        with self.assertRaises(ValueError):
            self.read()
        self.mailbox.assert_not_called()

    def test_stale_and_missing(self):
        with self.assertRaises(ValueError):
            self.read(uidvalidity="124")
        self.client.uid.assert_not_called()
        self.assertEqual(self.read(part_id="99")["status"], "not_found")

    def test_size_limit(self):
        with patch.object(app, "MAX_ATTACHMENT", 100):
            self.assertEqual(self.read(part_id="3")["status"], "too_large")
        self.client.uid.side_effect = None
        self.client.uid.return_value = ("OK", [b"1 (RFC822.SIZE 99999999)"])
        with self.assertRaises(ValueError):
            self.read()

    def test_pdf_encryption_and_blank_page(self):
        from pypdf import PdfWriter
        for encrypted, expected in [(False, "no_text"), (True, "encrypted")]:
            writer = PdfWriter()
            writer.add_blank_page(width=100, height=100)
            if encrypted:
                writer.encrypt("secret")
            stream = io.BytesIO()
            writer.write(stream)
            self.assertEqual(app.extract_pdf(stream.getvalue())["status"], expected)

    def test_pdf_text(self):
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
        writer = PdfWriter()
        page = writer.add_blank_page(width=200, height=200)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        content = DecodedStreamObject()
        content.set_data(b"BT /F1 12 Tf 20 100 Td (Invoice 123) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(content)
        stream = io.BytesIO()
        writer.write(stream)
        result = app.extract_pdf(stream.getvalue())
        self.assertEqual(result["status"], "ok")
        self.assertIn("Invoice 123", result["text"])

    def test_pdf_timeout(self):
        import subprocess
        with patch.object(app.subprocess, "run", side_effect=subprocess.TimeoutExpired("pdf", 10)):
            self.assertEqual(app.extract_pdf(b"pdf")["status"], "extraction_failed")
