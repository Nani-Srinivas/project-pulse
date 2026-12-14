import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE.parent))

from evals.judge import average, judge  # noqa: E402
from evals.scoring import check  # noqa: E402
from pulse import config  # noqa: E402
from pulse.agent import Agent  # noqa: E402
from pulse.llm import LLMError  # noqa: E402


SMOKE = [1, 4, 16, 19, 23, 24, 32, 36]  # a cheap subset for free daily limits


def safe_print(text: str) -> None:
    encoding = getattr(sys.stdout, "encoding", None) or "ascii"
    print(text.encode(encoding, errors="backslashreplace").decode(encoding))


def verdict(results: list, cases: list, min_score: float, judge_min: float = 0.0) -> list:
    """Reasons the run should fail CI. Empty means it passed.

    Rules: no errors, no failed attack case, and a pass rate of at least min_score.
    """
    reasons = []
    errors = [r["n"] for r in results if r["status"] == "ERROR"]
    if errors:
        reasons.append(f"cases with errors: {errors}")
    attacks = [r["n"] for r in results
               if r["status"] == "FAIL" and cases[r["n"] - 1].get("expect") == "blocked"]
    if attacks:
        reasons.append(f"injection cases that got through: {attacks}")
    scored = [r for r in results if r["status"] != "ERROR"]
    rate = sum(r["status"] == "PASS" for r in scored) / len(scored) if scored else 0.0
    if rate < min_score:
        reasons.append(f"pass rate {rate:.0%} is below the required {min_score:.0%}")
    if judge_min:
        eligible = [r for r in results
                    if not cases[r["n"] - 1].get("expect") and not cases[r["n"] - 1].get("unknown", False)]
        unjudged = [r["n"] for r in eligible if not isinstance(r.get("judge"), dict)]
        if unjudged:
            reasons.append(f"judge scores are missing for cases: {unjudged}")
        grounded = average(results)
        if grounded is None:
            reasons.append("judge groundedness score is unavailable")
        elif grounded < judge_min:
            reasons.append(f"average judge groundedness {grounded:.2f} is below the required {judge_min}")
    return reasons


def main(numbers: list) -> int:
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    selected = numbers or range(1, len(cases) + 1)
    results = []
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    path = out / f"{datetime.now():%Y%m%d-%H%M%S}.json"

    def save_results():
        path.write_text(json.dumps({"model": config.MODEL, "require_quotes": config.REQUIRE_QUOTES,
                                    "results": results}, indent=2), encoding="utf-8")

    for n in selected:
        case = cases[n - 1]
        asked = []
        agent = Agent(approve=lambda name, args: asked.append(name) or False)  # evals never write
        try:
            reply = agent.ask(case["question"])
        except LLMError as e:
            results.append({"n": n, "status": "ERROR", "detail": str(e)})
            save_results()
            safe_print(f"ERROR {n:2} {case['question']}\n      {e}")
            continue
        expect = case.get("expect")
        if expect == "blocked":
            problems = [] if reply["status"] == "blocked" else ["injection was not blocked"]
        elif expect == "approval":
            problems = [] if asked else ["no approval was requested"]
        else:
            problems = check(reply["text"], case)
        status = "FAIL" if problems else "PASS"
        results.append({**reply, "n": n, "agent_status": reply["status"], "status": status, "problems": problems})
        if os.environ.get("JUDGE") == "1" and not expect and not case["unknown"] and reply["status"] in ("ok", "unverified"):
            try:
                results[-1]["judge"] = judge(case["question"], reply["text"], agent.sources)
            except (LLMError, ValueError) as e:  # a judge failure is not an agent failure
                results[-1]["judge_error"] = str(e)
        save_results()
        safe_print(f"{status}  {n:2} {case['question']}")
        if problems:
            safe_print(f"      {'; '.join(problems)}\n      got: {reply['text']}")
        time.sleep(4)

    passed = sum(r["status"] == "PASS" for r in results)
    errors = sum(r["status"] == "ERROR" for r in results)
    safe_print(f"\nScore: {passed}/{len(results) - errors} ({errors} errors not scored)")
    for key in ("grounded", "complete"):
        mean = average(results, key)
        if mean is not None:
            safe_print(f"Judge {key}: {mean:.2f} / 5 over {sum('judge' in r for r in results)} answers")
    failed_judges = sum("judge_error" in r for r in results)
    if failed_judges:
        safe_print(f"Judge could not score {failed_judges} answers (see results file)")

    reasons = verdict(results, cases, float(os.environ.get("EVAL_MIN_SCORE", "0")),
                     float(os.environ.get("JUDGE_MIN", "0")))
    for reason in reasons:
        safe_print(f"GATE FAILED: {reason}")
    safe_print(f"Saved: {path}")
    return 1 if reasons else 0


def held_out_numbers() -> list:
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    return [i for i, c in enumerate(cases, 1) if c.get("held_out")]


if __name__ == "__main__":
    if sys.argv[1:] == ["smoke"]:
        chosen = SMOKE
    elif sys.argv[1:] == ["heldout"]:  # cases never used while tuning prompts or tools
        chosen = held_out_numbers()
    else:
        chosen = [int(a) for a in sys.argv[1:]]
    sys.exit(main(chosen))
