import json
from datetime import datetime, timezone

from . import config

RUN_TYPES = {"model": "llm", "tool": "tool", "injection_check": "llm"}
PRIVATE = ("question", "result", "args", "issue")
_client_cache = None


def log(event: str, **details) -> None:
    config.TRACES.mkdir(exist_ok=True)
    row = {"time": datetime.now().isoformat(timespec="seconds"), "event": event, **details}
    with open(config.TRACES / "trace.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row, default=str) + "\n")
    export(event, details)


def _client():
    global _client_cache
    if _client_cache is None:
        from langsmith import Client  # only needed when LANGSMITH_API_KEY is set
        _client_cache = Client(api_key=config.LANGSMITH_API_KEY)
    return _client_cache


def export(event: str, details: dict) -> None:
    """Optional copy of each trace event to LangSmith. Never lets a tracing problem break the app."""
    if not config.LANGSMITH_API_KEY:
        return
    external_sources = config.SOURCE != "local" or any(source != "local" for source in config.DOC_SOURCES)
    if external_sources or not config.LANGSMITH_INCLUDE_CONTENT:
        details = {k: ("<withheld>" if k in PRIVATE else v) for k, v in details.items()}
    try:
        now = datetime.now(timezone.utc)
        _client().create_run(
            name=event, run_type=RUN_TYPES.get(event, "chain"), inputs=details, outputs={"event": event},
            project_name=config.LANGSMITH_PROJECT, start_time=now, end_time=now,
        )
    except Exception:  # noqa: BLE001
        pass
