"""Reads and writes the fictional data in the data/ folder."""
import json
import os
import tempfile
import threading

from .. import config

_LOCK = threading.RLock()


def load_tickets() -> list:
    with _LOCK:
        return json.loads((config.DATA / "tickets.json").read_text(encoding="utf-8"))


def _write_tickets(tickets: list) -> None:
    target = config.DATA / "tickets.json"
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=config.DATA, delete=False) as f:
            temp_path = f.name
            f.write(json.dumps(tickets, indent=2))
        os.replace(temp_path, target)
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)


def _backup():
    return config.DATA / "tickets.original.json"


def update_status(ticket_id: str, status: str) -> bool:
    with _LOCK:
        tickets = load_tickets()
        ticket = next((t for t in tickets if t["id"] == ticket_id), None)
        if ticket is None:
            return False
        if not _backup().exists():  # keep the untouched sample data so it can be restored
            _backup().write_text((config.DATA / "tickets.json").read_text(encoding="utf-8"), encoding="utf-8")
        ticket["status"] = status
        _write_tickets(tickets)
        return True


def reset_tickets() -> bool:
    """Undo every change made through update_status. Returns False if nothing needed undoing."""
    with _LOCK:
        backup = _backup()
        if not backup.exists():
            return False
        tickets = json.loads(backup.read_text(encoding="utf-8"))
        _write_tickets(tickets)
        backup.unlink()
        return True


def load_docs() -> list:
    files = sorted((config.DATA / "docs").glob("*.md"))
    return [f.read_text(encoding="utf-8") for f in files]
