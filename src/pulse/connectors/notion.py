"""Optional, read-only Notion connector: pages of one database become documents with ids like NOT-1.

Create an internal integration, share ONE test database with it, and keep real company pages out of it.
Page text is sent to your model provider, and free providers may log prompts.
Not verified against a live Notion workspace in this repo's tests, which use a fake HTTP layer.
"""
import os

import requests

API = "https://api.notion.com/v1"
VERSION = "2022-06-28"
MAX_PAGES = 20
MAX_CHARS = 2000
TEXT_BLOCKS = ("paragraph", "heading_1", "heading_2", "heading_3", "bulleted_list_item", "numbered_list_item", "to_do", "quote")


def _headers() -> dict:
    return {"Authorization": f"Bearer {os.environ['NOTION_TOKEN']}", "Notion-Version": VERSION,
            "Content-Type": "application/json"}


def _plain(rich: list) -> str:
    return "".join(part.get("plain_text", "") for part in rich or [])


def _title(page: dict) -> str:
    for prop in (page.get("properties") or {}).values():
        if prop.get("type") == "title":
            return _plain(prop.get("title")) or "Untitled"
    return "Untitled"


def _body(page_id: str) -> str:
    r = requests.get(f"{API}/blocks/{page_id}/children", headers=_headers(), params={"page_size": 100}, timeout=30)
    r.raise_for_status()
    lines = []
    for block in r.json().get("results", []):
        kind = block.get("type")
        if kind in TEXT_BLOCKS:
            text = _plain((block.get(kind) or {}).get("rich_text"))
            if text:
                lines.append(f"- {text}")
    return "\n".join(lines)[:MAX_CHARS]


def load_docs() -> list:
    database = os.environ["NOTION_DATABASE_ID"]
    r = requests.post(f"{API}/databases/{database}/query", headers=_headers(), json={"page_size": MAX_PAGES}, timeout=30)
    r.raise_for_status()
    docs = []
    for number, page in enumerate(r.json().get("results", [])[:MAX_PAGES], 1):
        edited = (page.get("last_edited_time") or "")[:10]
        docs.append(f"[NOT-{number}] {_title(page)} (edited {edited})\n{_body(page['id'])}")
    return docs
