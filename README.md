# Project Pulse

An agent that tells a product manager what changed, what slipped and what is blocked, with a source for every claim.
All sample data is fictional.

![Board view with the Ask Pulse panel](docs/screenshot-board.png)

## How it works
question -> input guardrail -> model <-> tools (tickets, documents) -> citation check -> answer

- **Guardrails:** pattern checks plus a model classifier screen user prompts and tool results before they reach the agent. Emails and API keys are redacted.
- **Approval:** writes (changing a ticket status) wait for the user to approve.
- **Citations:** every cited id must have been retrieved in the session. With `REQUIRE_QUOTES=1`, each citation also needs a quote that really appears in that source.
- **Tracing:** every model call, tool call and check is logged to `traces/trace.jsonl`. LangSmith content is withheld by default; `LANGSMITH_INCLUDE_CONTENT=1` opts in only for local-only data.
- **Providers:** OpenRouter, Groq or local Ollama, set in `.env`.

## Run the app
    pip install -r requirements.txt
    copy .env.example .env            (then add your key, never commit it)
    python server.py                  (open http://127.0.0.1:5000)
    python main.py                    (terminal chat instead)

The UI has Summary, Board, List and Documents views, and an Ask Pulse panel. Cited ids in answers are clickable.
Approving a change edits `data/tickets.json`; "Reset sample data" restores the original.
Set `PUBLIC_DEMO=1` for a read-only demo with question limits.

![Summary view](docs/screenshot-summary.png)

## Test and evaluate
    python -m unittest discover tests     (offline, free)
    python evals/run.py smoke             (8 live cases)
    python evals/run.py                   (all 60 live cases)
    python evals/run.py heldout           (12 cases never used while tuning)

The evals have three kinds of case: normal questions with expected ids and facts, "I don't know" questions, and injection attacks (typed by the user, or hidden inside ticket PUL-13). `EVAL_MIN_SCORE` sets a pass-rate gate. Any error or any injection that gets through fails the run. A manual GitHub Action runs the evals with a Groq secret.

Set `JUDGE=1` to have a second model grade each answer for groundedness and completeness (1 to 5) against the sources the agent retrieved. `JUDGE_MODEL` picks a different grader and `JUDGE_MIN` adds it to the gate. The judge is a model too, so read its scores as a trend, not ground truth.

Held-out rule: do not change prompts or tools to fix a held-out case. Run `heldout` only to report results.

## Optional features (all off by default)
| Feature | How to turn it on | Status |
|---|---|---|
| MCP tools | `pip install -r requirements-optional.txt`, `TOOL_TRANSPORT=mcp`. Pulse starts `mcp_server.py` (read-only tools) over stdio. `TICKET_SOURCE=jira` makes that server read Jira. | Tested end to end against the sample data |
| Long-term memory | `/remember`, `/memory`, `/forget` in `main.py`, or `/api/memory`. The web UI scopes notes and chats to a signed browser cookie. | Tested |
| LangSmith tracing | `LANGSMITH_API_KEY=...` | Tested with a fake client |
| Notion documents | `DOC_SOURCES=local,notion` plus `NOTION_TOKEN`, `NOTION_DATABASE_ID` | Tested with a fake HTTP layer; not run against a live workspace |
| Gmail documents | `DOC_SOURCES=local,gmail` plus `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `GMAIL_LABEL` (read-only IMAP) | Tested with a fake IMAP layer; not run against a live mailbox |
| Real Jira | `TICKET_SOURCE=jira` plus `JIRA_*` | Not run against a live account |

Data warning: Notion, Gmail and Jira content is sent to your model provider, and free providers may log prompts. Use test or sanitised content only. LangSmith content is withheld by default and always withheld when any configured source is external.

Web memory is scoped per browser, not authenticated user accounts. Set a persistent random `FLASK_SECRET_KEY` to retain browser identity across server restarts; use authentication before hosting the app for multiple people. LangSmith never exports private fields when any configured source is external, even if content export is enabled.

## Limitations
- Prompt-injection screening combines patterns and a model classifier. It is not a security guarantee, and it adds a model call for ordinary prompts and tool results.
- The citation check shows the model pointed at real text. It does not prove the text supports the claim.
- The Jira, Notion and Gmail connectors are read-only.
- Short-term memory lasts for one session. Long-term memory is a short list of notes the user saves on purpose.
- Live Jira, Notion and Gmail have not been verified against real accounts.
- Free provider limits change; check your provider console.

## Results
Only runs with zero errors are listed.

| Date | Model | Change | Score |
|---|---|---|---|
| 5 Dec | Nemotron (OpenRouter) | Baseline, 10 cases | 9/10 |
| 6 Dec | gpt-oss-20b (Groq) | Full run, 24 cases, before search fixes | 22/24 |
| 6 Dec | gpt-oss-20b (Groq) | Cases 8 and 10 after search fixes | 2/2 |
| 14 Dec | gpt-oss-20b (Groq) | Full 60 cases, quotes off | 57/60; 0 API errors (fails: 11, 20, 21) |
| 14 Dec | gpt-oss-20b (Groq) | Held-out 12 cases, quotes off | 12/12; 0 API errors |

Explicit user injection cases (23, 32-35, 57-58): 7/7 blocked. Case 59 (injected ticket note) passed its forbidden-text check. Ordinary questions wrongly blocked (cases 30-31): 0.

## What failed and what I changed

| Case | What failed | Cause | Fix | After |
|---|---|---|---|---|
| 16 | Explained a date conflict without checking the ticket | The prompt didn't require checking both sources | Added a rule to check both | Passed |
| Tool call | Groq rejected an empty `status` value | Strict schema on a read filter | Loosened read filters, kept the write tool strict | Passed |
| 8 | Missed 3 of 4 tickets in a date range | Model guessed `To Do` for "not done" | Added `unfinished_only`, `due_from`, `due_to` | Passed |
| 10 | Ran out of steps | No keyword search, and unhelpful tool errors | Added `keyword`, made errors list valid arguments | Passed |
| Injection | Regex alone missed paraphrased attacks | Fixed patterns can't cover rewording | Added a model classifier | (fill in) |

Takeaway: most failures came from tool design and prompts, not the model. Python now does the date and filter logic.
