# Project Pulse

An agent that tells a product manager what changed, what slipped and what is blocked, with sources.
All sample data is fictional.

## How it works
question -> input guardrail -> model <-> tools (tickets, documents) -> citation check -> answer

- Pattern checks and a model classifier screen user prompts and tool results before they reach the agent.
- Writes need user approval.
- Every step is logged to traces/trace.jsonl.

## Run
    pip install -r requirements.txt
    copy .env.example .env            (then add your key)
    python main.py                    (chat)
    python -m unittest discover tests (offline)
    python evals/run.py smoke         (6 live cases)
    python evals/run.py               (all 24 cases)

## Limitations
- Prompt-injection screening combines patterns and a model classifier, but is not a security guarantee; it adds a model call for ordinary prompts and tool results.
- The citation check confirms an id was retrieved, not that it supports the claim.
- The Jira connector is read-only. Documents are always read from local files.
- Memory lasts for one session only.

## Results
| Date | Model | Change | Score |
|---|---|---|---|
| 5 Dec | Nemotron (OpenRouter) | Baseline, 3 tickets | 9/10 |
| 6 Dec | gpt-oss-20b (Groq) | Full run, before search fixes | 22/24 |
| 6 Dec | gpt-oss-20b (Groq) | Added date range, keyword search, clearer tool errors | (fill in after rerun) |


## What failed and what I changed

| Case | What failed | Cause | Fix | After |
|---|---|---|---|---|
| 16 | Explained a date conflict without checking the ticket | The prompt didn't require checking both sources | Added a rule to check both | Passed |
| Tool call | Groq rejected an empty `status` value | Strict schema on a read filter | Loosened read filters, kept the write tool strict | Passed |
| 8 | Missed 3 of 4 tickets in a date range | Model guessed `To Do` for "not done" | Added `unfinished_only`, `due_from`, `due_to` | (fill in) |
| 10 | Ran out of steps | No keyword search, and unhelpful tool errors | Added `keyword`, made errors list valid arguments | (fill in) |

Takeaway: most failures came from the tool design and prompts, not the model. Python now does the date and filter logic.


## Run the UI

    pip install -r requirements.txt
    streamlit run app.py

**What is blocked right now?**

![Blocked tickets with sources](docs/screenshot-blocked.png)

**Which unfinished tickets are overdue?**

![Overdue tickets with sources](docs/screenshot-overdue.png)

Each answer shows the exact tool calls the agent made and the tickets it cited. Approving a change edits `data/tickets.json`; use "Reset sample data" in the sidebar to undo it.