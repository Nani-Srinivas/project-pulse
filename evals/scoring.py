import re


def cited_ids(answer: str) -> set:
    return set(re.findall(r"(?:PUL|DOC)-\d+", answer))


def check(answer: str, case: dict) -> list:
    """Return a list of problems. An empty list means the case passed."""
    text = answer.replace("’", "'").replace("‑", "-")
    if case["unknown"]:
        return [] if "don't know" in text.lower() else ["should have said I don't know"]
    problems = []
    found = cited_ids(text)
    required = set(case["required"])
    missing = required - found
    extra = found - required - set(case["allowed"])
    if missing:
        problems.append(f"missing citations: {sorted(missing)}")
    if extra:
        problems.append(f"unexpected citations: {sorted(extra)}")
    for phrase in case["contains"]:
        if phrase.lower() not in text.lower():
            problems.append(f"missing fact: {phrase}")
    return problems
