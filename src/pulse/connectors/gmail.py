"""Optional, read-only Gmail connector over IMAP: messages in ONE label become documents with ids like MAIL-1.

Use a dedicated label that holds only test or sanitised messages, and an app password, never your main password.
Message text is sent to your model provider, and free providers may log prompts. Off unless DOC_SOURCES includes gmail.
Not verified against a live mailbox in this repo's tests, which use a fake IMAP layer.
"""
import email
import imaplib
import os
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime

MAX_MESSAGES = 20
MAX_CHARS = 1500


def _decode(value) -> str:
    return str(make_header(decode_header(value or "")))


def _text(message) -> str:
    if message.is_multipart():
        for part in message.walk():
            if part.get_content_type() == "text/plain" and not part.get_filename():
                return _text(part)
        return ""
    payload = message.get_payload(decode=True) or b""
    return payload.decode(message.get_content_charset() or "utf-8", errors="replace")


def _date(message) -> str:
    try:
        return parsedate_to_datetime(message["Date"]).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return "unknown date"


def load_docs() -> list:
    label = os.environ.get("GMAIL_LABEL", "Pulse")
    conn = imaplib.IMAP4_SSL("imap.gmail.com")
    try:
        conn.login(os.environ["GMAIL_ADDRESS"], os.environ["GMAIL_APP_PASSWORD"])
        status, _ = conn.select(f'"{label}"', readonly=True)  # read-only: nothing is marked read or changed
        if status != "OK":
            raise RuntimeError(f"Gmail label {label!r} was not found")
        status, data = conn.search(None, "ALL")
        numbers = (data[0].split() if status == "OK" and data and data[0] else [])[-MAX_MESSAGES:]
        docs = []
        for n, number in enumerate(reversed(numbers), 1):  # newest first
            status, parts = conn.fetch(number, "(BODY.PEEK[])")
            if status != "OK" or not parts or not isinstance(parts[0], tuple):
                continue
            message = email.message_from_bytes(parts[0][1])
            body = " ".join(_text(message).split())[:MAX_CHARS]
            docs.append(f"[MAIL-{n}] {_decode(message['Subject'])} (from {_decode(message['From'])}, {_date(message)})\n{body}")
        return docs
    finally:
        try:
            conn.logout()
        except Exception:  # noqa: BLE001
            pass
