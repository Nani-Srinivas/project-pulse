"""Notion and Gmail connectors, tested against fake network layers. Not a substitute for a live check."""
import sys
import unittest
from email.message import EmailMessage
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pulse import citations, config, tools  # noqa: E402
from pulse.connectors import gmail, notion  # noqa: E402


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


class NotionTests(unittest.TestCase):
    ENV = {"NOTION_TOKEN": "token", "NOTION_DATABASE_ID": "db1"}

    def fake_post(self, url, **kwargs):
        self.assertTrue(url.endswith("/databases/db1/query"))
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer token")
        return FakeResponse({"results": [{
            "id": "page-1", "last_edited_time": "2026-12-03T10:00:00.000Z",
            "properties": {"Name": {"type": "title", "title": [{"plain_text": "Launch checklist"}]}}}]})

    def fake_get(self, url, **kwargs):
        self.assertIn("/blocks/page-1/children", url)
        return FakeResponse({"results": [
            {"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "QA signs off by Friday"}]}},
            {"type": "image", "image": {}},
            {"type": "to_do", "to_do": {"rich_text": [{"plain_text": "Book the vendor call"}]}}]})

    def test_pages_become_documents_with_citable_ids(self):
        with mock.patch.dict("os.environ", self.ENV), mock.patch("requests.post", self.fake_post), \
                mock.patch("requests.get", self.fake_get):
            docs = notion.load_docs()
        self.assertEqual(len(docs), 1)
        self.assertTrue(docs[0].startswith("[NOT-1] Launch checklist (edited 2026-12-03)"))
        self.assertIn("- QA signs off by Friday", docs[0])
        self.assertIn("- Book the vendor call", docs[0])
        self.assertNotIn("image", docs[0])
        self.assertIn("NOT-1", citations.index(docs))


class GmailTests(unittest.TestCase):
    def message(self):
        m = EmailMessage()
        m["Subject"] = "Vendor keys delayed"
        m["From"] = "Vendor Co <ops@vendor.example>"
        m["Date"] = "Thu, 03 Dec 2026 09:00:00 +0000"
        m.set_content("The API keys will arrive on 2026-12-09.")
        return m.as_bytes()

    def fake_connection(self):
        conn = mock.Mock()
        conn.login.return_value = ("OK", [b""])
        conn.select.return_value = ("OK", [b"1"])
        conn.search.return_value = ("OK", [b"1"])
        conn.fetch.return_value = ("OK", [(b"1 (BODY[] {10}", self.message()), b")"])
        return conn

    def test_messages_become_documents_and_the_mailbox_is_opened_read_only(self):
        conn = self.fake_connection()
        env = {"GMAIL_ADDRESS": "me@example.com", "GMAIL_APP_PASSWORD": "app-password", "GMAIL_LABEL": "Pulse"}
        with mock.patch.dict("os.environ", env), mock.patch("imaplib.IMAP4_SSL", return_value=conn):
            docs = gmail.load_docs()
        self.assertEqual(len(docs), 1)
        self.assertTrue(docs[0].startswith("[MAIL-1] Vendor keys delayed"))
        self.assertIn("2026-12-09", docs[0])
        self.assertEqual(conn.select.call_args.kwargs, {"readonly": True})
        self.assertEqual(conn.fetch.call_args.args[1], "(BODY.PEEK[])")
        conn.logout.assert_called_once()

    def test_missing_label_is_a_clear_error(self):
        conn = self.fake_connection()
        conn.select.return_value = ("NO", [b"not found"])
        with mock.patch.dict("os.environ", {"GMAIL_ADDRESS": "a", "GMAIL_APP_PASSWORD": "b"}), \
                mock.patch("imaplib.IMAP4_SSL", return_value=conn):
            with self.assertRaises(RuntimeError):
                gmail.load_docs()
        conn.logout.assert_called_once()


class DocSourceTests(unittest.TestCase):
    def test_sources_are_combined(self):
        with mock.patch.object(config, "DOC_SOURCES", ["local", "notion"]), \
                mock.patch("pulse.connectors.notion.load_docs", return_value=["[NOT-1] Extra page\n- text"]):
            docs = tools.read_documents("")
        self.assertTrue(any("[DOC-1]" in d for d in docs))
        self.assertTrue(any("[NOT-1]" in d for d in docs))

    def test_unknown_source_is_rejected(self):
        with mock.patch.object(config, "DOC_SOURCES", ["dropbox"]):
            with self.assertRaises(ValueError):
                tools.read_documents("")


if __name__ == "__main__":
    unittest.main()
