"""Reads and writes the fictional data in the data/ folder."""
import json

from .. import config


def load_tickets() -> list:
    return json.loads((config.DATA / "tickets.json").read_text(encoding="utf-8"))


def update_status(ticket_id: str, status: str) -> bool:
    tickets = load_tickets()
    for t in tickets:
        if t["id"] == ticket_id:
            t["status"] = status
            (config.DATA / "tickets.json").write_text(json.dumps(tickets, indent=2), encoding="utf-8")
            return True
    return False


def load_docs() -> list:
    files = sorted((config.DATA / "docs").glob("*.md"))
    return [f.read_text(encoding="utf-8") for f in files]
