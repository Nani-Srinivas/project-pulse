"use strict";

// ---------- small helpers ----------
const SID = Math.random().toString(36).slice(2) + Date.now().toString(36); // a new chat session per page load
const $ = (selector, root = document) => root.querySelector(selector);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const fmt = (d) => (d ? `${MONTHS[+d.slice(5, 7) - 1]} ${+d.slice(8, 10)}` : "No date");
const fmtFull = (d) => (d ? `${fmt(d)}, ${d.slice(0, 4)}` : "No date");
const BOARD_COLUMNS = ["To Do", "In Progress", "Blocked", "Done"];
const SUGGESTIONS = [
  { label: "What is blocked right now?", q: "What is blocked right now?" },
  { label: "Which unfinished tickets are overdue?", q: "Which unfinished tickets are overdue?" },
  { label: "Why did the beta date change?", q: "The roadmap and the tickets show different beta dates. What is the current date and why do they differ?" },
  { label: "What risks has the team written down?", q: "What risks has the team written down?" },
  { label: "Change PUL-9 to Done (needs approval)", q: "Mark ticket PUL-9 as Done." },
];
const PALETTE = ["#1d7afc", "#8f4cc8", "#c25100", "#1f845a", "#b42a63", "#0f7a8a"];

const S = {
  data: null, view: "summary", filter: { q: "", owner: "", flag: "" }, showCancelled: false,
  chat: [], busy: false, pending: null, flash: null,
};

async function api(path, body) {
  const res = await fetch(path, {
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json", "X-Session": SID },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok && !data.text) throw new Error(data.error || res.statusText);
  return data;
}

const ticketById = (id) => S.data.tickets.find((t) => t.id === id);
const docById = (id) => S.data.docs.find((d) => d.id === id);
const slug = (status) => status.toLowerCase().replace(/\s+/g, "");
const lozenge = (status) => `<span class="lozenge ${slug(status)}">${esc(status)}</span>`;
const initials = (name) => {
  const words = name.trim().split(/\s+/);
  return (words.length > 1 ? words[0][0] + words[1][0] : name.trim().slice(0, 2)).toUpperCase();
};
const colorFor = (name) => PALETTE[[...name].reduce((a, c) => a + c.charCodeAt(0), 0) % PALETTE.length];
const avatar = (owner) => owner
  ? `<span class="avatar" style="background:${colorFor(owner)}" title="${esc(owner)}">${esc(initials(owner))}</span>`
  : `<span class="avatar none" title="Unassigned">?</span>`;
const dueFlag = (t) => t.due
  ? `<span class="flag ${t.overdue ? "overdue" : ""}" title="${t.overdue ? `${t.days_overdue} days overdue` : `Due ${fmtFull(t.due)}`}">${t.overdue ? "&#9888; " : ""}${fmt(t.due)}</span>`
  : `<span class="flag">No date</span>`;
const movedFlag = (t) => (t.moved ? `<span class="flag moved" title="Due date moved from ${fmtFull(t.original_due)}">&#8635; Moved</span>` : "");

function toast(message) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove("show"), 2600);
}

// ---------- filtering ----------
function shown() {
  const { q, owner, flag } = S.filter;
  return S.data.tickets.filter((t) => {
    if (q && !`${t.id} ${t.title} ${t.note || ""} ${t.owner || ""}`.toLowerCase().includes(q.toLowerCase())) return false;
    if (owner === "__none" ? t.owner : owner && t.owner !== owner) return false;
    if (flag === "overdue" && !t.overdue) return false;
    if (flag === "blocked" && t.status !== "Blocked") return false;
    if (flag === "moved" && !(t.moved && t.open)) return false;
    if (flag === "unowned" && !(t.unowned && t.open)) return false;
    return true;
  });
}

// ---------- views ----------
function renderNav() {
  document.querySelectorAll("#nav button").forEach((b) => b.classList.toggle("active", b.dataset.view === S.view));
}

function renderView() {
  renderNav();
  const el = $("#view");
  if (!S.data) { el.innerHTML = `<p class="empty">Loading...</p>`; return; }
  if (S.view === "summary") el.innerHTML = summaryHtml();
  else if (S.view === "docs") el.innerHTML = docsHtml();
  else {
    el.innerHTML = `<div class="page-head"><h1>${S.view === "board" ? "Board" : "List"}</h1></div>
      <p class="page-sub" id="count"></p><div id="filters"></div><div id="content"></div>`;
    renderFilters();
    renderContent();
  }
}

function summaryHtml() {
  const { brief, tickets, docs, config } = S.data;
  const tile = (flag, tone, label, ids) => `<button class="tile ${tone}" type="button" data-action="flag" data-flag="${flag}">
      <div class="tile-count">${ids.length}</div><div class="tile-label">${label}</div><span class="tile-link">View on board</span></button>`;
  const attention = tickets
    .filter((t) => t.overdue || t.status === "Blocked")
    .sort((a, b) => b.days_overdue - a.days_overdue || a.id.localeCompare(b.id));
  const why = (t) => [t.overdue ? `${t.days_overdue} days overdue (due ${fmt(t.due)})` : "", t.status === "Blocked" && t.note ? t.note : ""]
    .filter(Boolean).join(" · ");
  const rows = attention.map((t) => `<button class="row-btn" type="button" data-action="open-ticket" data-id="${esc(t.id)}">
      <span class="key">${esc(t.id)}</span>
      <span><span class="row-title">${esc(t.title)}</span><span class="row-why">${esc(why(t))}</span></span>
      <span class="row-tags">${lozenge(t.status)}${avatar(t.owner)}</span></button>`).join("");
  const recent = [...docs].sort((a, b) => b.written.localeCompare(a.written));
  return `<div class="page-head"><h1>Summary</h1></div>
    <p class="page-sub">What needs attention as of ${fmtFull(config.today)} (a fixed demo date).</p>
    <div class="tiles">
      ${tile("overdue", "red", "Overdue", brief.overdue)}
      ${tile("blocked", "red", "Blocked", brief.blocked)}
      ${tile("moved", "amber", "Due date moved", brief.moved)}
      ${tile("unowned", "gray", "No owner", brief.unowned)}
    </div>
    <h2>Needs attention</h2>
    <div class="panel">${rows || `<p class="empty">Nothing is overdue or blocked.</p>`}</div>
    <div class="brief-cta">
      <button class="btn primary" type="button" data-action="ask" data-q="Write a short weekly brief: what changed, what slipped and what is blocked.">Write this week's brief</button>
      <span class="hint">Ask Pulse writes it from the sources. Open the citations to check it.</span>
    </div>
    <h2>Recent decisions and updates</h2>
    <div class="decisions">${recent.map(docCard).join("")}</div>`;
}

const docTitle = (d) => d.title.replace(/\s*\((?:written\s+)?\d{4}-\d{2}-\d{2}\)/, "");
const docCard = (d) => `<button class="doc-card" type="button" data-action="open-doc" data-id="${esc(d.id)}">
    <span class="key">${esc(d.id)}${d.written ? ` · ${fmt(d.written)}` : ""}</span>
    <h3>${esc(docTitle(d))}</h3>
    <ul>${d.lines.map((l) => `<li>${esc(l)}</li>`).join("")}</ul></button>`;

function docsHtml() {
  return `<div class="page-head"><h1>Documents</h1></div>
    <p class="page-sub">Roadmap, meeting notes, vendor updates and the risk log. Ask Pulse reads these too.</p>
    <div class="decisions">${S.data.docs.map(docCard).join("")}</div>`;
}

function renderFilters() {
  const { brief, tickets } = S.data;
  const owners = [...new Set(tickets.map((t) => t.owner).filter(Boolean))].sort();
  const pill = (flag, label, n) => `<button class="pill ${S.filter.flag === flag ? "on" : ""}" type="button" data-action="flag" data-flag="${flag}" aria-pressed="${S.filter.flag === flag}">${label}${n === null ? "" : `<span class="n">${n}</span>`}</button>`;
  const cancelled = tickets.filter((t) => t.status === "Cancelled").length;
  $("#filters").innerHTML = `<div class="filters">
      <input type="search" id="q" placeholder="Search tickets" value="${esc(S.filter.q)}" aria-label="Search tickets">
      <select id="owner" aria-label="Owner">
        <option value="">All owners</option>
        ${owners.map((o) => `<option value="${esc(o)}" ${S.filter.owner === o ? "selected" : ""}>${esc(o)}</option>`).join("")}
        <option value="__none" ${S.filter.owner === "__none" ? "selected" : ""}>Unassigned</option>
      </select>
      ${pill("", "All", null)}${pill("overdue", "Overdue", brief.overdue.length)}${pill("blocked", "Blocked", brief.blocked.length)}
      ${pill("moved", "Date moved", brief.moved.length)}${pill("unowned", "No owner", brief.unowned.length)}
      ${S.view === "board" ? `<button class="pill ${S.showCancelled ? "on" : ""}" type="button" data-action="toggle-cancelled">Show cancelled<span class="n">${cancelled}</span></button>` : ""}
    </div>`;
  $("#q").addEventListener("input", (e) => { S.filter.q = e.target.value; renderContent(); });
  $("#owner").addEventListener("change", (e) => { S.filter.owner = e.target.value; renderContent(); });
}

function renderContent() {
  const list = shown();
  const active = S.filter.q || S.filter.owner || S.filter.flag;
  $("#count").textContent = `${list.length} of ${S.data.tickets.length} tickets${active ? " match your filters" : ""}`;
  $("#content").innerHTML = S.view === "board" ? boardHtml(list) : listHtml(list);
  S.flash = null;
}

function cardHtml(t) {
  return `<button class="card ${t.status === "Cancelled" ? "cancelled" : ""} ${S.flash === t.id ? "flash" : ""}" type="button" data-action="open-ticket" data-id="${esc(t.id)}">
      <div class="card-title">${esc(t.title)}</div>
      ${t.note ? `<div class="card-note">${esc(t.note)}</div>` : ""}
      <div class="card-flags">${dueFlag(t)}${movedFlag(t)}</div>
      <div class="card-foot"><span class="key">${esc(t.id)}</span>${avatar(t.owner)}</div></button>`;
}

function boardHtml(list) {
  const columns = S.showCancelled ? [...BOARD_COLUMNS, "Cancelled"] : BOARD_COLUMNS;
  return `<div class="board">${columns.map((status) => {
    const items = list.filter((t) => t.status === status);
    return `<section class="column" aria-label="${esc(status)}">
      <div class="column-head">${esc(status)} <span class="count">${items.length}</span></div>
      <div class="cards">${items.map(cardHtml).join("") || `<div class="empty">No tickets</div>`}</div></section>`;
  }).join("")}</div>`;
}

function listHtml(list) {
  if (!list.length) return `<div class="panel"><p class="empty">No tickets match these filters.</p></div>`;
  return `<div class="table-wrap"><table class="table"><thead><tr><th>Key</th><th>Summary</th><th>Status</th><th>Owner</th><th>Due</th></tr></thead><tbody>
    ${list.map((t) => `<tr tabindex="0" data-action="open-ticket" data-id="${esc(t.id)}">
      <td class="key">${esc(t.id)}</td><td>${esc(t.title)}</td><td>${lozenge(t.status)}</td>
      <td><span class="who">${avatar(t.owner)}${esc(t.owner || "Unassigned")}</span></td>
      <td>${dueFlag(t)} ${movedFlag(t)}</td></tr>`).join("")}</tbody></table></div>`;
}

// ---------- modals ----------
function openModal(html) {
  $("#modal-root").innerHTML = `<div class="backdrop" data-action="close-backdrop">${html}</div>`;
  const close = $("#modal-root .icon-btn");
  if (close) close.focus();
}
const closeModal = () => { $("#modal-root").innerHTML = ""; };
const closeIcon = `<svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 3.5l9 9m0-9l-9 9" stroke="currentColor" stroke-width="1.6" fill="none"/></svg>`;

function openTicket(id) {
  const t = ticketById(id);
  if (!t) { toast(`${id} was not found`); return; }
  const mentions = S.data.docs.filter((d) => [d.title, ...d.lines].some((line) => line.toLowerCase().includes(t.id.toLowerCase()) || line.toLowerCase().includes(t.title.toLowerCase())));
  const due = t.overdue ? `${fmtFull(t.due)} <span class="flag overdue">${t.days_overdue} days overdue</span>` : fmtFull(t.due);
  openModal(`<div class="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
    <div class="modal-head"><div style="flex:1"><span class="key">${esc(t.id)}</span><h3 id="modal-title">${esc(t.title)}</h3></div>
      <button class="icon-btn" type="button" data-action="close-modal" aria-label="Close">${closeIcon}</button></div>
    <div class="modal-body">
      <div><h4>Notes</h4><p style="margin:0">${t.note ? esc(t.note) : `<span class="hint">No notes.</span>`}</p>
        ${mentions.length ? `<h4 style="margin-top:18px">Mentioned in</h4><div class="sources">${mentions.map((d) => `<button type="button" data-action="open-doc" data-id="${esc(d.id)}"><span class="cite">${esc(d.id)}</span><span class="t">${esc(docTitle(d))}</span></button>`).join("")}</div>` : ""}
      </div>
      <div class="fields">
        <div><div class="field-label">Status</div><div class="field-value">${lozenge(t.status)}</div></div>
        <div><div class="field-label">Owner</div><div class="field-value">${avatar(t.owner)}${esc(t.owner || "Unassigned")}</div></div>
        <div><div class="field-label">Due date</div><div class="field-value">${due}</div></div>
        ${t.moved ? `<div><div class="field-label">Originally due</div><div class="field-value">${fmtFull(t.original_due)} ${movedFlag(t)}</div></div>` : ""}
      </div></div>
    <div class="modal-foot"><button class="btn primary" type="button" data-action="ask" data-q="Summarize ticket ${esc(t.id)}.">Ask Pulse about this ticket</button></div></div>`);
}

function openDoc(id) {
  const d = docById(id);
  if (!d) { toast(`${id} was not found`); return; }
  openModal(`<div class="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title" style="width:min(560px,100%)">
    <div class="modal-head"><div style="flex:1"><span class="key">${esc(d.id)}${d.written ? ` · ${fmtFull(d.written)}` : ""}</span><h3 id="modal-title">${esc(docTitle(d))}</h3></div>
      <button class="icon-btn" type="button" data-action="close-modal" aria-label="Close">${closeIcon}</button></div>
    <div style="padding:4px 20px 22px"><ul class="doc-lines">${d.lines.map((l) => `<li>${esc(l)}</li>`).join("")}</ul></div></div>`);
}

const openRef = (id) => (id.startsWith("DOC-") ? openDoc(id) : openTicket(id));

// ---------- Ask Pulse ----------
function renderText(text) {
  let html = esc(text);
  html = html.replace(/\[([^\]]*)\]/g, (match, inner) => {
    if (!/^\s*(?:(?:PUL|DOC)-\d+\s*[,;]?\s*)+$/.test(inner)) return match;
    return inner.match(/(?:PUL|DOC)-\d+/g).map((id) => {
      const item = ticketById(id) || docById(id);
      const title = item ? (item.title.length > 60 ? item.title.slice(0, 57) + "..." : item.title) : "Not found";
      return `<button class="cite" type="button" data-action="open-ref" data-id="${id}" title="${esc(title)}">${id}</button>`;
    }).join(" ");
  });
  html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/`([^`]+)`/g, "<code>$1</code>");
  const out = [];
  let inList = false;
  for (const line of html.split("\n")) {
    const item = line.match(/^\s*(?:[-*•]|\d+\.)\s+(.*)/);
    if (item) { if (!inList) { out.push("<ul>"); inList = true; } out.push(`<li>${item[1]}</li>`); continue; }
    if (inList) { out.push("</ul>"); inList = false; }
    if (line.trim()) out.push(`<p>${line}</p>`);
  }
  if (inList) out.push("</ul>");
  return out.join("");
}

const VERDICTS = {
  ok: ["ok", "&#10003; Every cited source was retrieved"],
  unverified: ["warn", "&#9888; Some citations could not be verified"],
  blocked: ["bad", "&#9940; Blocked by the injection check"],
  step_limit: ["warn", "&#9888; Stopped after too many steps"],
  pending: ["warn", "Waiting for your approval"],
  error: ["bad", "&#9888; Something went wrong"],
  done: ["ok", "&#10003; Change applied"],
  declined: ["", "Change declined"],
};

function fmtCall(call) {
  let args = {};
  try { args = JSON.parse(call.args || "{}"); } catch (e) { /* show the name only */ }
  return `${call.name}(${Object.entries(args).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ")})`;
}

function botHtml(m) {
  let [tone, verdict] = VERDICTS[m.status] || ["", ""];
  if (m.status === "ok" && !(m.cited || []).length) [tone, verdict] = ["", "No sources cited"];
  const sources = (m.cited || []).map((id) => ({ id, item: ticketById(id) || docById(id) })).filter((s) => s.item);
  return `<div class="msg-bot"><span class="bot-mark" aria-hidden="true">P</span><div class="bot-body">
    <div class="bot-text">${renderText(m.text)}</div>
    ${verdict ? `<div class="verdict ${tone}">${verdict}</div>` : ""}
    ${sources.length ? `<div class="sources">${sources.map(({ id, item }) => `<button type="button" data-action="open-ref" data-id="${id}">
        <span class="cite">${id}</span><span class="t">${esc(item.title.replace(/\s*\((?:written\s+)?\d{4}-\d{2}-\d{2}\)/, ""))}</span>${item.status ? lozenge(item.status) : ""}</button>`).join("")}</div>` : ""}
    ${m.calls && m.calls.length ? `<details class="calls"><summary>How I answered &middot; ${m.calls.length} tool call${m.calls.length === 1 ? "" : "s"}</summary>${m.calls.map((c) => `<code>${esc(fmtCall(c))}</code>`).join("")}</details>` : ""}
  </div></div>`;
}

function approvalHtml() {
  const writes = S.data.config.writes;
  return `<div class="approval"><b>Pulse wants to make a change</b>
    <span>Nothing happens until you approve.</span><code>${esc(S.pending.label)}</code>
    <div class="actions">
      <button class="btn primary" type="button" data-action="decide" data-approve="1" ${writes && !S.busy ? "" : "disabled"}>Approve</button>
      <button class="btn" type="button" data-action="decide" data-approve="0" ${S.busy ? "disabled" : ""}>Deny</button></div>
    ${writes ? `<small>Approving edits the sample data. Use "Reset sample data" to undo it.</small>` : `<small>Changes are disabled in this demo.</small>`}</div>`;
}

function renderChat() {
  const box = $("#chat");
  let html = "";
  if (!S.chat.length && !S.busy) {
    html += `<p class="hint">Ask in plain language. Every claim should cite a ticket or document you can open.</p>
      <div class="suggest">${SUGGESTIONS.map((s) => `<button type="button" data-action="ask" data-q="${esc(s.q)}">${esc(s.label)}</button>`).join("")}</div>`;
  }
  for (const m of S.chat) html += m.role === "user" ? `<div class="msg-user">${esc(m.text)}</div>` : botHtml(m);
  if (S.busy) html += `<div class="msg-bot"><span class="bot-mark" aria-hidden="true">P</span><div class="typing" aria-label="Thinking"><i></i><i></i><i></i></div></div>`;
  if (S.pending) html += approvalHtml();
  box.innerHTML = html;
  box.scrollTop = box.scrollHeight;
  $("#send").disabled = S.busy || !!S.pending;
}

function openAsk() { document.body.classList.add("ask-open"); }

async function send(question) {
  question = (question || "").trim();
  if (!question || S.busy || S.pending) return;
  openAsk();
  S.chat.push({ role: "user", text: question });
  S.busy = true;
  renderChat();
  try {
    const reply = await api("/api/ask", { question });
    S.chat.push({ role: "assistant", ...reply });
    S.pending = reply.pending || null;
  } catch (e) {
    S.chat.push({ role: "assistant", text: `The request failed: ${e.message}`, status: "error" });
  }
  S.busy = false;
  renderChat();
}

async function decide(approve) {
  S.busy = true;
  renderChat();
  try {
    const reply = await api("/api/decision", { approve });
    S.chat.push({ role: "assistant", ...reply });
    S.pending = null;
    if (approve && reply.status === "done") {
      S.flash = reply.ticket_id;
      S.data = await api("/api/state");
      if (S.view !== "board") S.view = "board"; // show the change where it is easiest to see
      renderView();
    }
  } catch (e) {
    S.chat.push({ role: "assistant", text: `The request failed: ${e.message}`, status: "error" });
    S.pending = null;
  }
  S.busy = false;
  renderChat();
}

// ---------- events ----------
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-action]");
  if (!el) return;
  const { action, id, view, flag, q, approve } = el.dataset;
  if (action === "close-backdrop" && e.target !== el) return;
  switch (action) {
    case "view": S.view = view; renderView(); break;
    case "flag": S.filter.flag = S.filter.flag === flag ? "" : flag; if (S.view === "summary" || S.view === "docs") S.view = "board"; renderView(); break;
    case "toggle-cancelled": S.showCancelled = !S.showCancelled; renderFilters(); renderContent(); break;
    case "open-ticket": openTicket(id); break;
    case "open-doc": openDoc(id); break;
    case "open-ref": openRef(id); break;
    case "close-modal": case "close-backdrop": closeModal(); break;
    case "ask": closeModal(); send(q); break;
    case "decide": decide(approve === "1"); break;
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeModal();
  if (e.key === "Enter" && e.target.matches("tr[data-action]")) e.target.click();
});

$("#composer").addEventListener("submit", (e) => {
  e.preventDefault();
  const box = $("#question");
  const text = box.value;
  box.value = "";
  box.style.height = "auto";
  send(text);
});
$("#question").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#composer").requestSubmit(); }
});
$("#question").addEventListener("input", (e) => {
  e.target.style.height = "auto";
  e.target.style.height = `${Math.min(e.target.scrollHeight, 120)}px`;
});
$("#toggle-ask").addEventListener("click", () => document.body.classList.toggle("ask-open"));
$("#close-ask").addEventListener("click", () => document.body.classList.remove("ask-open"));
$("#new-chat").addEventListener("click", async () => {
  if (S.busy) return;
  await api("/api/reset-chat", {}).catch(() => {});
  S.chat = []; S.pending = null;
  renderChat();
});
$("#reset-data").addEventListener("click", async () => {
  try {
    const result = await api("/api/reset-data", {});
    S.data = await api("/api/state");
    renderView();
    toast(result.restored ? "Sample data restored" : "Sample data was already unchanged");
  } catch (e) { toast(e.message); }
});

// ---------- start ----------
(async function start() {
  if (window.innerWidth <= 1100) document.body.classList.remove("ask-open");
  renderChat();
  try {
    S.data = await api("/api/state");
    const c = S.data.config;
    $("#model-chip").textContent = `${c.provider} · ${c.model}`;
    if (!c.writes) $("#reset-data").hidden = true;
  } catch (e) {
    $("#view").innerHTML = `<p class="empty">Could not load the project data: ${esc(e.message)}</p>`;
    return;
  }
  renderView();
  renderChat();
})();
