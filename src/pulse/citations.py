"""Checks that every cited id was actually retrieved. It does not prove the claim is true."""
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
