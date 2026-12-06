import time

import requests

from . import config

URLS = {
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
    "ollama": "http://localhost:11434/v1/chat/completions",
}


class LLMError(Exception):
    pass


def chat(messages: list, tools: list, retries: int = 2) -> dict:
    """Send the conversation to the model and return its next message."""
    local = config.PROVIDER == "ollama"
    if config.PROVIDER not in URLS:
        raise LLMError(f"PROVIDER must be one of {list(URLS)}")
    if not local and not config.API_KEY:
        raise LLMError("OPENROUTER_API_KEY is missing. Add it to the .env file.")
    payload = {"model": config.MODEL, "temperature": 0, "messages": messages, "tools": tools}
    error = "unknown error"
    for attempt in range(retries + 1):
        start = time.time()
        try:
            r = requests.post(
                URLS[config.PROVIDER],
                headers={} if local else {"Authorization": f"Bearer {config.API_KEY}"},
                json=payload,
                timeout=600 if local else 90,  # local models can be slow
            )
        except requests.RequestException as e:
            error = str(e)
        else:
            if r.ok:
                data = r.json()
                message = (data.get("choices") or [{}])[0].get("message") or {}
                if message.get("content") or message.get("tool_calls"):
                    return {
                        "message": message,
                        "model": data.get("model"),
                        "seconds": round(time.time() - start, 1),
                        "usage": data.get("usage", {}),
                    }
                error = f"empty response: {data}"
            else:
                error = f"{r.status_code}: {r.text}"
                if r.status_code not in (429, 500, 502, 503):
                    break
        if attempt < retries:
            time.sleep(10)
    raise LLMError(error)
