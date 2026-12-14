"""Citation checks.

Basic check: every cited id was retrieved this session.
Quote check (REQUIRE_QUOTES=1): every cited id also needs a quote that really appears in that source.
A real quote proves the model pointed at actual text. It still does not prove the quote supports the claim.
"""
import re

ID = re.compile(r"\b[A-Z][A-Z0-9]*-\d+\b")


def cited(answer: str) -> set:
    groups = re.findall(r"[\[【]([^\]】]*)[\]】]", answer.replace("‑", "-"))
    return {i for g in groups for i in ID.findall(g)}


def problems(answer: str, evidence: set) -> str:
    if "don't know" in answer.replace("’", "'").lower():
        return ""
    found = cited(answer)
    if not found:
        return "the answer has no citations"
    unknown = found - evidence
    return f"these ids were never retrieved: {sorted(unknown)}" if unknown else ""


# ---- quote check ----
HEADER = re.compile(r"^[\s*#_>]*evidence[\s*:_]*$", re.IGNORECASE | re.MULTILINE)
QUOTE_LINE = re.compile(r"""^[\s*\-\u2022>]*\[?([A-Z][A-Z0-9]*-\d+)\]?\s*[:\-\u2013\u2014]?\s*["\u201c](.+?)["\u201d]\s*$""")
MIN_QUOTE = 4  # shorter quotes prove nothing


def index(result) -> dict:
    """Map each item id in a tool result to the text of that item."""
    found = {}
    for item in result if isinstance(result, list) else [result]:
        if isinstance(item, dict) and isinstance(item.get("id"), str) and ID.fullmatch(item["id"]):
            text = " ".join(f"{k}: {v}" for k, v in item.items() if v is not None)
            found.setdefault(item["id"], []).append(text)
        elif isinstance(item, str):
            m = re.match(r"\s*\[([A-Z][A-Z0-9]*-\d+)\]", item)
            if m:
                found.setdefault(m.group(1), []).append(item)
    return found


def split_evidence(answer: str):
    """Split an answer into (body, [(id, quote), ...]) using its final 'Evidence:' block."""
    matches = list(HEADER.finditer(answer))
    if not matches:
        return answer, []
    start = matches[-1]
    quotes = []
    for line in answer[start.end():].splitlines():
        m = QUOTE_LINE.match(line)
        if m:
            quotes.append((m.group(1), m.group(2)))
    return answer[:start.start()].rstrip(), quotes


def _norm(text: str) -> str:
    for ch in "\"'\u201c\u201d\u2018\u2019":
        text = text.replace(ch, "")
    return " ".join(text.lower().replace("\u2011", "-").split())


def check_quotes(answer: str, evidence: set, sources: dict):
    """Return (body, quotes, issue). Each quote is {"id", "quote", "verified"}. An empty issue means it passed."""
    body, pairs = split_evidence(answer)
    if "don't know" in body.replace("\u2019", "'").lower():
        return body, [], ""
    checked = []
    for i, q in pairs:
        wanted = _norm(q)
        ok = len(wanted) >= MIN_QUOTE and any(wanted in _norm(t) for t in sources.get(i, []))
        checked.append({"id": i, "quote": q, "verified": ok})
    issue = problems(body, evidence)
    if issue:
        return body, checked, issue
    fake = [f'[{c["id"]}] "{c["quote"]}"' for c in checked if not c["verified"]]
    if fake:
        return body, checked, f"these quotes were not found in their sources: {fake}"
    unquoted = cited(body) - {c["id"] for c in checked}
    if unquoted:
        return body, checked, f"no evidence quote for: {sorted(unquoted)}"
    return body, checked, ""
