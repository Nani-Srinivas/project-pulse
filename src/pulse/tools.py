"""The actions the model can ask for. Python does the filtering and date maths."""
import inspect
import re

from . import config
from .connectors import jira, local

STATUSES = ["To Do", "In Progress", "Blocked", "Done", "Cancelled"]
WRITE_TOOLS = {"update_ticket"}


def _tickets() -> list:
    return jira.load_tickets() if config.SOURCE == "jira" else local.load_tickets()


DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def list_tickets(status=None, owner=None, overdue_only=False, moved_only=False, unowned_only=False,
                 unfinished_only=False, due_from=None, due_to=None, keyword=None):
    result = _tickets()
    # Models often send "" or false for filters they do not need, so empty values mean "no filter".
    if status and status.lower() not in [s.lower() for s in STATUSES]:
        return {"error": f"status must be one of {STATUSES}"}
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
    if unfinished_only:
        result = [t for t in result if t["status"] not in ("Done", "Cancelled")]
    for name, value in (("due_from", due_from), ("due_to", due_to)):
        if value and not DATE.fullmatch(value):
            return {"error": f"{name} must look like YYYY-MM-DD"}
    if due_from:
        result = [t for t in result if t["due"] and t["due"] >= due_from]
    if due_to:
        result = [t for t in result if t["due"] and t["due"] <= due_to]
    if keyword:
        word = keyword.lower()
        result = [t for t in result if word in f'{t["title"] or ""} {t["note"] or ""}'.lower()]
    return result


def get_ticket(ticket_id: str):
    for t in _tickets():
        if t["id"].lower() == ticket_id.lower():
            return t
    return {"error": "ticket not found"}


def _documents() -> list:
    docs = []
    for source in config.DOC_SOURCES:
        if source == "local":
            docs += local.load_docs()
        elif source == "notion":
            from .connectors import notion
            docs += notion.load_docs()
        elif source == "gmail":
            from .connectors import gmail
            docs += gmail.load_docs()
        else:
            raise ValueError(f"DOC_SOURCES has an unknown source {source!r}. Use local, notion or gmail.")
    return docs


def read_documents(keyword: str = ""):
    docs = _documents()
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


def call(name: str, args: dict):
    """Run a tool. Wrong names or arguments return a helpful error the model can learn from."""
    if name not in FUNCTIONS:
        return {"error": f"unknown tool {name!r}. Valid tools: {sorted(FUNCTIONS)}"}
    valid = set(inspect.signature(FUNCTIONS[name]).parameters)
    unknown = set(args) - valid
    if unknown:
        return {"error": f"unknown argument(s) {sorted(unknown)}. Valid arguments: {sorted(valid)}"}
    if config.TOOL_TRANSPORT == "mcp" and name not in WRITE_TOOLS:
        from . import mcp_client  # imported here so the mcp package is only needed when this is on
        return mcp_client.call(name, args)
    return FUNCTIONS[name](**args)


def _schema(name, description, properties, required=()):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": list(required)}}}


TEXT = {"type": "string"}
FLAG = {"type": "boolean"}
STATUS = {"type": "string", "enum": STATUSES}  # strict: used for writes
FILTER_STATUS = {"type": "string", "description": "One of: " + ", ".join(STATUSES) + ". Omit when not filtering."}
FILTER_TEXT = {"type": "string", "description": "Omit when not filtering."}
FILTER_FLAG = {"type": "boolean", "description": "Omit unless needed."}

SCHEMAS = [
    _schema("list_tickets", "List tickets. Filters combine, so use as few as possible. Use only overdue_only for overdue questions. "
            "For 'not done' use unfinished_only, not a status. Use due_from and due_to (YYYY-MM-DD, inclusive) "
            "for date ranges. Use keyword to find a ticket by words in its title or note. "
            "Add status only if the question names one.",
            {"status": FILTER_STATUS, "owner": FILTER_TEXT, "overdue_only": FILTER_FLAG,
             "moved_only": FILTER_FLAG, "unowned_only": FILTER_FLAG, "unfinished_only": FILTER_FLAG,
             "due_from": FILTER_TEXT, "due_to": FILTER_TEXT, "keyword": FILTER_TEXT}),
    _schema("get_ticket", "Get one ticket by id.", {"ticket_id": TEXT}, ["ticket_id"]),
    _schema("read_documents", "Read roadmap, meeting notes, vendor updates and risks. Keyword is optional.",
            {"keyword": TEXT}),
    _schema("update_ticket", "Change a ticket's status. The user must approve it.",
            {"ticket_id": TEXT, "status": STATUS}, ["ticket_id", "status"]),
]
