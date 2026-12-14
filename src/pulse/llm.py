import time

import requests

from . import config

PROVIDERS = {
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "ollama": "http://localhost:11434/v1/chat/completions",
}
KEY_NAMES = {"openrouter": "OPENROUTER_API_KEY", "groq": "GROQ_API_KEY"}  # ollama needs no key


class LLMError(Exception):
    pass


def _retry_after(response) -> float:
    try:
        return float(response.headers.get("retry-after", 10))
    except (TypeError, ValueError):
        return 10.0


def chat(messages: list, tools: list, retries: int = 3, model: str = None) -> dict:
    """Send the conversation to the model and return its next message."""
    provider = config.PROVIDER
    if provider not in PROVIDERS:
        raise LLMError(f"PROVIDER must be one of {list(PROVIDERS)}")
    headers = {}
    if provider in KEY_NAMES:
        key = config.KEYS.get(provider)
        if not key:
            raise LLMError(f"{KEY_NAMES[provider]} is missing. Add it to the .env file.")
        headers["Authorization"] = f"Bearer {key}"
    payload = {"model": model or config.MODEL, "temperature": 0, "messages": messages}
    if tools:  # some providers reject an empty tool list
        payload["tools"] = tools
    timeout = 600 if provider == "ollama" else 90  # local models can be slow
    error = "unknown error"
    for attempt in range(retries + 1):
        start = time.time()
        wait = 10.0
        try:
            r = requests.post(PROVIDERS[provider], headers=headers, json=payload, timeout=timeout)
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
                wait = _retry_after(r)
                if wait > 60:  # a daily limit: waiting here will not help
                    break
        if attempt < retries:
            time.sleep(wait)
    raise LLMError(error)
