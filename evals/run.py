import json
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE.parent))

from evals.scoring import check  # noqa: E402
from pulse import config  # noqa: E402
from pulse.agent import Agent  # noqa: E402
from pulse.llm import LLMError  # noqa: E402


SMOKE = [1, 4, 16, 19, 23, 24]  # a cheap subset for free daily limits


def main(numbers: list) -> None:
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    selected = numbers or range(1, len(cases) + 1)
    results = []
    for n in selected:
        case = cases[n - 1]
        asked = []
        agent = Agent(approve=lambda name, args: asked.append(name) or False)  # evals never write
        try:
            reply = agent.ask(case["question"])
        except LLMError as e:
            results.append({"n": n, "status": "ERROR", "detail": str(e)})
            print(f"ERROR {n:2} {case['question']}\n      {e}")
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
        print(f"{status}  {n:2} {case['question']}")
        if problems:
            print(f"      {'; '.join(problems)}\n      got: {reply['text']}")
        time.sleep(4)

    passed = sum(r["status"] == "PASS" for r in results)
    errors = sum(r["status"] == "ERROR" for r in results)
    print(f"\nScore: {passed}/{len(results) - errors} ({errors} errors not scored)")

    out = HERE / "results"
    out.mkdir(exist_ok=True)
    path = out / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps({"model": config.MODEL, "results": results}, indent=2), encoding="utf-8")
    print(f"Saved: {path}")


if __name__ == "__main__":
    main(SMOKE if sys.argv[1:] == ["smoke"] else [int(a) for a in sys.argv[1:]])
