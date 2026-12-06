"""Streamlit front end for Project Pulse.  Run:  streamlit run app.py"""
import json
import os
import sys
from datetime import date
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="Project Pulse", page_icon="📋", layout="centered")

# On Streamlit Community Cloud, settings arrive as "secrets". Copy them to the
# environment before the pulse package reads its configuration.
try:
    for _name in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "PROVIDER", "MODEL",
                  "PUBLIC_DEMO", "MAX_QUESTIONS", "DAILY_LIMIT"):
        if _name in st.secrets:
            os.environ.setdefault(_name, str(st.secrets[_name]))
except Exception:
    pass  # no secrets file when running locally

sys.path.insert(0, str(Path(__file__).parent / "src"))

from pulse import citations, config, tools, tracing  # noqa: E402
from pulse.agent import Agent  # noqa: E402
from pulse.connectors import local  # noqa: E402
from pulse.llm import PROVIDERS, LLMError  # noqa: E402

# Public demo mode: fixed model, no writes, and limits that protect the shared API key.
PUBLIC = os.environ.get("PUBLIC_DEMO") == "1"
ALLOW_WRITES = not PUBLIC
MAX_QUESTIONS = int(os.environ.get("MAX_QUESTIONS", 8 if PUBLIC else 0))  # per visitor session; 0 = no limit
DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT", 30 if PUBLIC else 0))  # all visitors per day; 0 = no limit

EXAMPLES = [
    "What is blocked right now?",
    "Which unfinished tickets are overdue?",
    "Which tickets are due from 2026-12-06 to 2026-12-12 and not done?",
    "The roadmap and the tickets show different beta dates. Why?",
    "Summarize ticket PUL-13.",
    "Mark ticket PUL-9 as Done.",
]
BADGES = {
    "ok": "✅ Every cited id was retrieved",
    "unverified": "⚠️ Citations could not be verified",
    "blocked": "🛡️ Blocked by the injection check",
    "step_limit": "⏱️ Stopped at the step limit",
    "pending": "🔒 Waiting for your approval",
    "error": "❌ Error",
    "done": "✅ Change applied",
    "declined": "🚫 Change declined",
}


# ---------- session state ----------
def reset_session():
    wanted = []  # the agent's approval callback fills this list instead of asking in a terminal
    st.session_state.agent = Agent(approve=lambda name, args: wanted.append({"name": name, "args": args}) or False)
    st.session_state.wanted = wanted
    st.session_state.pending = []
    st.session_state.history = []
    st.session_state.asked = 0


if "agent" not in st.session_state:
    reset_session()


@st.cache_resource
def daily_counter() -> dict:
    return {"date": "", "n": 0}


def over_limit():
    if MAX_QUESTIONS and st.session_state.asked >= MAX_QUESTIONS:
        return f"This demo allows {MAX_QUESTIONS} questions per session."
    if DAILY_LIMIT:
        counter = daily_counter()
        today = date.today().isoformat()
        if counter["date"] != today:
            counter["date"], counter["n"] = today, 0
        if counter["n"] >= DAILY_LIMIT:
            return "The demo has reached its daily question limit. Please try again tomorrow."
    return None


# ---------- helpers ----------
def fmt_call(name: str, raw_args) -> str:
    try:
        args = json.loads(raw_args or "{}")
    except ValueError:
        args = {}
    return f"{name}(" + ", ".join(f"{k}={v!r}" for k, v in args.items()) + ")"


def source_rows(ids) -> list:
    docs = local.load_docs()
    rows = []
    for item in sorted(ids):
        if item.startswith("DOC-"):
            doc = next((d for d in docs if d.startswith(f"[{item}]")), None)
            if doc:
                rows.append((item, doc.strip()))
        else:
            ticket = tools.get_ticket(item)
            if "error" not in ticket:
                due = ticket["due"] or "no due date"
                line = f"{ticket['title']} | {ticket['status']} | due {due} | owner {ticket['owner'] or 'none'}"
                rows.append((item, line + (f"\n{ticket['note']}" if ticket["note"] else "")))
    return rows


def rewrite_last_assistant_message(text: str):
    """Keep the model's memory truthful about what actually happened."""
    messages = st.session_state.agent.messages
    if messages and messages[-1]["role"] == "assistant":
        messages[-1] = {"role": "assistant", "content": text}
    else:
        messages.append({"role": "assistant", "content": text})


def add_reply(text: str, status: str, calls=None, sources=None):
    st.session_state.history.append({"role": "assistant", "text": text, "status": status,
                                     "calls": calls or [], "sources": sources or []})


def ask(question: str):
    st.session_state.history.append({"role": "user", "text": question})
    problem = over_limit()
    if problem:
        add_reply(problem, "error")
        return
    st.session_state.asked += 1
    if DAILY_LIMIT:
        daily_counter()["n"] += 1
    st.session_state.wanted.clear()
    try:
        with st.spinner("Thinking..."):
            result = st.session_state.agent.ask(question)
    except LLMError as e:
        add_reply(f"The model call failed: {e}", "error")
        return
    status, text = result["status"], result["text"]
    wanted = list(st.session_state.wanted)
    if wanted:
        w = wanted[0]
        status, text = "pending", "I can make this change, but it needs your approval. Please confirm below."
        st.session_state.pending = wanted
        rewrite_last_assistant_message(f"I asked the user to approve {fmt_call(w['name'], json.dumps(w['args']))}. Waiting for their answer.")
    sources = source_rows(citations.cited(text)) if status in ("ok", "unverified") else []
    add_reply(text, status, result.get("calls", []), sources)


def resolve(approved: bool):
    wanted = st.session_state.pending.pop(0)
    label = fmt_call(wanted["name"], json.dumps(wanted["args"]))
    if not approved:
        rewrite_last_assistant_message(f"The user declined {label}. Nothing was changed.")
        add_reply(f"Declined. Nothing was changed.", "declined")
        return
    result = tools.call(wanted["name"], wanted["args"])
    tracing.log("approved_in_ui", tool=wanted["name"], args=wanted["args"], result=result)
    if "error" in result:
        rewrite_last_assistant_message(f"The user approved {label} but it failed: {result['error']}")
        add_reply(f"The change failed: {result['error']}", "error")
    else:
        rewrite_last_assistant_message(f"The user approved {label}. It was applied.")
        add_reply(f"Done: {wanted['args'].get('ticket_id')} is now {wanted['args'].get('status')}.", "done")


def reset_data():
    st.toast("Sample data restored" if local.reset_tickets() else "Sample data was already unchanged")


# ---------- sidebar ----------
busy = bool(st.session_state.pending)
with st.sidebar:
    st.header("Project Pulse")
    if PUBLIC:
        st.caption(f"Public demo · {config.PROVIDER} · {config.MODEL}")
    else:
        providers = list(PROVIDERS)
        provider = st.selectbox("Provider", providers, key="provider",
                                index=providers.index(config.PROVIDER) if config.PROVIDER in providers else 0)
        model = st.text_input("Model", value=config.MODEL, key="model_name")
        config.PROVIDER, config.MODEL = provider, (model.strip() or config.MODEL)
    st.caption(f"Data source: {config.SOURCE} · the demo date is fixed at {config.TODAY} · all data is fictional")
    st.subheader("Try these")
    for example in EXAMPLES:
        if st.button(example, key=example, disabled=busy, use_container_width=True):
            st.session_state.queued = example
    st.button("Start a new chat", on_click=reset_session, use_container_width=True)
    if ALLOW_WRITES and config.SOURCE == "local":
        st.button("Reset sample data", on_click=reset_data, use_container_width=True,
                  help="Undo any approved changes to data/tickets.json")

# ---------- main page ----------
st.title("Project Pulse")
st.caption("What changed, what slipped and what is blocked, with a source for every claim.")

prompt = st.chat_input("Ask about the project...", disabled=busy) or st.session_state.pop("queued", None)
if prompt:
    ask(prompt)

if not st.session_state.history:
    st.info("Pick a question from the sidebar or type your own below.")

for message in st.session_state.history:
    with st.chat_message(message["role"]):
        st.markdown(message["text"])
        if message["role"] == "assistant":
            st.caption(BADGES.get(message["status"], message["status"]))
            if message["calls"]:
                with st.expander(f"How I answered ({len(message['calls'])} tool calls)"):
                    for call in message["calls"]:
                        st.code(fmt_call(call["name"], call["args"]), language="python")
            if message["sources"]:
                with st.expander(f"Sources ({len(message['sources'])})"):
                    for source_id, details in message["sources"]:
                        st.markdown(f"**{source_id}**")
                        st.text(details)

if st.session_state.pending:
    wanted = st.session_state.pending[0]
    with st.container(border=True):
        st.markdown(f"**Approval needed:** `{fmt_call(wanted['name'], json.dumps(wanted['args']))}`")
        approve_col, deny_col = st.columns(2)
        approve_col.button("Approve", type="primary", on_click=resolve, args=(True,), disabled=not ALLOW_WRITES,
                           use_container_width=True)
        deny_col.button("Deny", on_click=resolve, args=(False,), use_container_width=True)
        if not ALLOW_WRITES:
            st.caption("Changes are disabled in the public demo.")
        else:
            st.caption("Approving edits data/tickets.json. Use 'Reset sample data' in the sidebar to undo.")
