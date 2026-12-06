import json
from datetime import datetime

from . import config


def log(event: str, **details) -> None:
    config.TRACES.mkdir(exist_ok=True)
    row = {"time": datetime.now().isoformat(timespec="seconds"), "event": event, **details}
    with open(config.TRACES / "trace.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row, default=str) + "\n")
