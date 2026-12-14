"""Web front end for Project Pulse.

Run:   python server.py        then open http://127.0.0.1:5000
The page itself lives in web/. This file is a thin API around the same agent the tests and evals use.
"""
import json
import hashlib
import os
import re
import secrets
import sys
import threading
from collections import OrderedDict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from flask import Flask, jsonify, request, send_from_directory, session as browser_session  # noqa: E402

from pulse import citations, config, memory, tools, tracing  # noqa: E402
from pulse.agent import Agent  # noqa: E402
from pulse.connectors import local  # noqa: E402
from pulse.llm import LLMError  # noqa: E402

# Public demo mode: no writes, and limits that protect a shared API key. Enforced here, not in the browser.
PUBLIC = os.environ.get("PUBLIC_DEMO") == "1"
ALLOW_WRITES = not PUBLIC and config.SOURCE == "local"
MAX_QUESTIONS = int(os.environ.get("MAX_QUESTIONS", 8 if PUBLIC else 0))  # per browser session; 0 = no limit
DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT", 30 if PUBLIC else 0))  # all visitors per day; 0 = no limit
MAX_SESSIONS = 200

app = Flask(__name__, static_folder=str(ROOT / "web"), static_url_path="/static")
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
DAILY = {"date": "", "count": 0}
SESSIONS: "OrderedDict[str, Session]" = OrderedDict()


# ---------- sessions ----------
class Session:
    """One browser tab: its own agent (short-term memory) and any write waiting for approval."""

    def __init__(self, memory_file=None):
        self.wanted = []  # the agent's approval callback records held-back writes here
        self.pending = []
        self.asked = 0
        self.lock = threading.Lock()
        self.agent = Agent(approve=lambda name, args: self.wanted.append({"name": name, "args": args}) or False,
                           use_memory=ALLOW_WRITES, memory_file=memory_file)


def browser_id() -> str:
    identity = browser_session.get("browser_id")
    if not identity:
        identity = secrets.token_urlsafe(32)
        browser_session["browser_id"] = identity
        browser_session.permanent = True
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def session_key() -> str:
    sid = (request.headers.get("X-Session") or "default")[:64]
    return f"{browser_id()}:{sid}"


def memory_file() -> Path:
    return config.MEMORY.parent / "memory" / f"{browser_id()}.json"


def refresh_browser_memory() -> None:
    prefix = f"{browser_id()}:"
    for key, session in list(SESSIONS.items()):
        if key.startswith(prefix):
            with session.lock:
                session.agent.refresh_memory()


def current_session() -> Session:
    sid = session_key()
    if sid not in SESSIONS:
        SESSIONS[sid] = Session(memory_file())
        while len(SESSIONS) > MAX_SESSIONS:
            SESSIONS.popitem(last=False)
    SESSIONS.move_to_end(sid)
    return SESSIONS[sid]


def over_limit(session: Session):
    if MAX_QUESTIONS and session.asked >= MAX_QUESTIONS:
        return f"This demo allows {MAX_QUESTIONS} questions per session."
    if DAILY_LIMIT:
        today = date.today().isoformat()
        if DAILY["date"] != today:
            DAILY["date"], DAILY["count"] = today, 0
        if DAILY["count"] >= DAILY_LIMIT:
            return "The demo has reached its daily question limit. Please try again tomorrow."
    return None


# ---------- data for the page ----------
def ticket_view(t: dict) -> dict:
    is_open = t["status"] not in ("Done", "Cancelled")
    overdue = bool(is_open and t["due"] and t["due"] < config.TODAY)
    days = (date.fromisoformat(config.TODAY) - date.fromisoformat(t["due"])).days if overdue else 0
    return {**t, "open": is_open, "overdue": overdue, "days_overdue": days,
            "moved": bool(t["original_due"]), "unowned": not t["owner"]}


def parse_docs() -> list:
    docs = []
    for text in local.load_docs():
        lines = text.strip().splitlines()
        match = re.match(r"\[(DOC-\d+)\]\s*(.*)", lines[0]) if lines else None
        if not match:
            continue
        written = re.search(r"\d{4}-\d{2}-\d{2}", match.group(2))
        docs.append({"id": match.group(1), "title": match.group(2), "written": written.group(0) if written else "",
                     "lines": [re.sub(r"^[-*]\s*", "", x).strip() for x in lines[1:] if x.strip()]})
    return docs


def build_state() -> dict:
    tickets = [ticket_view(t) for t in tools.list_tickets()]

    def ids(test):
        return [t["id"] for t in tickets if test(t)]

    return {
        "tickets": tickets,
        "docs": parse_docs(),
        "brief": {
            "overdue": ids(lambda t: t["overdue"]),
            "blocked": ids(lambda t: t["status"] == "Blocked"),
            "moved": ids(lambda t: t["moved"] and t["open"]),
            "unowned": ids(lambda t: t["unowned"] and t["open"]),
        },
        "config": {"provider": config.PROVIDER, "model": config.MODEL, "today": config.TODAY,
                   "public": PUBLIC, "writes": ALLOW_WRITES, "source": config.SOURCE,
                   "max_questions": MAX_QUESTIONS},
    }


def label(name: str, args: dict) -> str:
    return f"{name}(" + ", ".join(f"{k}={v!r}" for k, v in args.items()) + ")"


def set_last_assistant_message(session: Session, text: str):
    """Keep the model's memory truthful about what actually happened."""
    messages = session.agent.messages
    if messages and messages[-1]["role"] == "assistant":
        messages[-1] = {"role": "assistant", "content": text}
    else:
        messages.append({"role": "assistant", "content": text})


def reply(text, status, **extra):
    return jsonify({"text": text, "status": status, "calls": [], "cited": [], "pending": None, **extra})


# ---------- routes ----------
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/state")
def state():
    return jsonify(build_state())


@app.post("/api/ask")
def ask():
    session = current_session()
    question = str((request.get_json(silent=True) or {}).get("question", "")).strip()
    if not question or len(question) > 1000:
        return jsonify(error="Type a question of up to 1000 characters."), 400
    if session.pending:
        return jsonify(error="Approve or deny the waiting change first."), 409
    problem = over_limit(session)
    if problem:
        return reply(problem, "error")
    with session.lock:
        session.asked += 1
        if DAILY_LIMIT:
            DAILY["count"] += 1
        session.wanted.clear()
        try:
            result = session.agent.ask(question)
        except LLMError as e:
            return reply(f"The model call failed: {e}", "error")
        status, text = result["status"], result["text"]
        pending = None
        if session.wanted:
            session.pending = list(session.wanted)
            wanted = session.pending[0]
            status = "pending"
            text = "I can make this change, but it needs your approval."
            pending = {"label": label(wanted["name"], wanted["args"]), "ticket_id": wanted["args"].get("ticket_id"),
                       "status": wanted["args"].get("status")}
            set_last_assistant_message(session, f"I asked the user to approve {pending['label']}. Waiting for their answer.")
    cited = sorted(citations.cited(text)) if status in ("ok", "unverified") else []
    calls = [{"name": c["name"], "args": c["args"]} for c in result.get("calls", [])]
    return jsonify({"text": text, "status": status, "calls": calls, "cited": cited, "pending": pending,
                    "quotes": result.get("quotes", [])})


@app.post("/api/decision")
def decision():
    session = current_session()
    approved = bool((request.get_json(silent=True) or {}).get("approve"))
    with session.lock:
        if not session.pending:
            return jsonify(error="Nothing is waiting for approval."), 400
        if approved and not ALLOW_WRITES:
            return jsonify(error="Changes are disabled in this demo."), 403
        wanted = session.pending.pop(0)
    text_label = label(wanted["name"], wanted["args"])
    ticket_id = wanted["args"].get("ticket_id")
    if not approved:
        set_last_assistant_message(session, f"The user declined {text_label}. Nothing was changed.")
        return reply("Declined. Nothing was changed.", "declined")
    result = tools.call(wanted["name"], wanted["args"])
    tracing.log("approved_in_ui", tool=wanted["name"], args=wanted["args"], result=result)
    if "error" in result:
        set_last_assistant_message(session, f"The user approved {text_label} but it failed: {result['error']}")
        return reply(f"The change failed: {result['error']}", "error")
    set_last_assistant_message(session, f"The user approved {text_label}. It was applied.")
    return reply(f"Done: {ticket_id} is now {wanted['args'].get('status')}.", "done", ticket_id=ticket_id)


@app.get("/api/memory")
def memory_list():
    return jsonify(notes=memory.load(memory_file()) if ALLOW_WRITES else [], enabled=ALLOW_WRITES)


@app.post("/api/memory")
def memory_add():
    if not ALLOW_WRITES:
        return jsonify(error="Notes are disabled in this demo."), 403
    try:
        note = memory.add(str((request.get_json(silent=True) or {}).get("text", "")), memory_file())
    except ValueError as e:
        return jsonify(error=str(e)), 400
    current_session()
    refresh_browser_memory()
    return jsonify(note=note)


@app.delete("/api/memory/<int:note_id>")
def memory_remove(note_id):
    if not ALLOW_WRITES:
        return jsonify(error="Notes are disabled in this demo."), 403
    if not memory.remove(note_id, memory_file()):
        return jsonify(error="No such note."), 404
    current_session()
    refresh_browser_memory()
    return jsonify(ok=True)


@app.post("/api/reset-chat")
def reset_chat():
    SESSIONS.pop(session_key(), None)
    return jsonify(ok=True)


@app.post("/api/reset-data")
def reset_data():
    if not ALLOW_WRITES:
        return jsonify(error="Changes are disabled in this demo."), 403
    return jsonify(restored=local.reset_tickets())


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=port, debug=False, threaded=True)
