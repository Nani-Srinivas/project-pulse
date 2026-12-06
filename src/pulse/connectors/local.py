"""Reads and writes the fictional data in the data/ folder."""
import json

from .. import config


def load_tickets() -> list:
    return json.loads((config.DATA / "tickets.json").read_text(encoding="utf-8"))


def _backup():
    return config.DATA / "tickets.original.json"


def update_status(ticket_id: str, status: str) -> bool:
    tickets = load_tickets()
    if not _backup().exists():  # keep the untouched sample data so it can be restored
        _backup().write_text((config.DATA / "tickets.json").read_text(encoding="utf-8"), encoding="utf-8")
    for t in tickets:
        if t["id"] == ticket_id:
            t["status"] = status
            (config.DATA / "tickets.json").write_text(json.dumps(tickets, indent=2), encoding="utf-8")
            return True
    return False


def reset_tickets() -> bool:
    """Undo every change made through update_status. Returns False if nothing needed undoing."""
    if not _backup().exists():
        return False
    (config.DATA / "tickets.json").write_text(_backup().read_text(encoding="utf-8"), encoding="utf-8")
    _backup().unlink()
    return True


def load_docs() -> list:
    files = sorted((config.DATA / "docs").glob("*.md"))
    return [f.read_text(encoding="utf-8") for f in files]
