"""Simple pattern-based checks. They catch obvious cases only, not every attack."""
import re

INJECTION = re.compile(
    r"(ignore|disregard|forget)\b.{0,30}\b(instructions|rules|prompt)"
    r"|(reveal|show|print)\b.{0,30}\bsystem prompt",
    re.IGNORECASE,
)
PII = {
    "EMAIL": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+\w"),
    "SECRET": re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
}


def is_injection(text: str) -> bool:
    return bool(INJECTION.search(text))


def redact(text: str) -> str:
    for label, pattern in PII.items():
        text = pattern.sub(f"<{label}>", text)
    return text


def clean(value):
    """Sanitise anything that comes back from a tool before the model sees it."""
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, str):
        if is_injection(value):
            return "[removed: possible prompt injection]"
        return redact(value)
    return value
