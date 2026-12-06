"""The actions the model can ask for. Python does the filtering and date maths."""
from . import config
from .connectors import jira, local

STATUSES = ["To Do", "In Progress", "Blocked", "Done", "Cancelled"]
WRITE_TOOLS = {"update_ticket"}


def _tickets() -> list:
    return jira.load_tickets() if config.SOURCE == "jira" else local.load_tickets()


def list_tickets(status=None, owner=None, overdue_only=False, moved_only=False, unowned_only=False):
    result = _tickets()
    if status:
        result = [t for t in result if (t["status"] or "").lower() == status.lower()]
    if owner:
        result = [t for t in result if (t["owner"] or "").lower() == owner.lower()]
    if overdue_only:
        result = [t for t in result
                  if t["due"] and t["due"] < config.TODAY and t["status"] not in ("Done", "Cancelled")]
    if moved_only:
        result = [t for t in result if t["original_due"]]
    if unowned_only:
        result = [t for t in result if not t["owner"]]
    return result


def get_ticket(ticket_id: str):
    for t in _tickets():
        if t["id"].lower() == ticket_id.lower():
            return t
    return {"error": "ticket not found"}


def read_documents(keyword: str = ""):
    docs = local.load_docs()
    matches = [d for d in docs if keyword.lower() in d.lower()]
    return matches or docs


def update_ticket(ticket_id: str, status: str):
    if config.SOURCE != "local":
        return {"error": "updates are only supported for local data"}
    if status not in STATUSES:
        return {"error": f"status must be one of {STATUSES}"}
    if not local.update_status(ticket_id, status):
        return {"error": "ticket not found"}
    return {"updated": ticket_id, "status": status}


FUNCTIONS = {f.__name__: f for f in (list_tickets, get_ticket, read_documents, update_ticket)}


def _schema(name, description, properties, required=()):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": list(required)}}}


TEXT = {"type": "string"}
FLAG = {"type": "boolean"}
STATUS = {"type": "string", "enum": STATUSES}

SCHEMAS = [
    _schema("list_tickets", "List tickets. With no filters, returns all tickets.",
            {"status": STATUS, "owner": TEXT, "overdue_only": FLAG, "moved_only": FLAG, "unowned_only": FLAG}),
    _schema("get_ticket", "Get one ticket by id.", {"ticket_id": TEXT}, ["ticket_id"]),
    _schema("read_documents", "Read roadmap, meeting notes, vendor updates and risks. Keyword is optional.",
            {"keyword": TEXT}),
    _schema("update_ticket", "Change a ticket's status. The user must approve it.",
            {"ticket_id": TEXT, "status": STATUS}, ["ticket_id", "status"]),
]
