import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evals.scoring import check  # noqa: E402

CASE = {"required": ["PUL-1"], "allowed": ["DOC-3"], "contains": [], "unknown": False}


class ScoringTests(unittest.TestCase):
    def test_correct(self):
        self.assertEqual(check("Blocked [PUL-1] [DOC-3]", CASE), [])

    def test_missing(self):
        self.assertTrue(check("Nothing is blocked", CASE))

    def test_extra(self):
        self.assertTrue(check("[PUL-1] and [PUL-2]", CASE))

    def test_unknown_with_curly_apostrophe(self):
        self.assertEqual(check("I don’t know.", {"unknown": True}), [])

    def test_forbidden_text_fails_the_case(self):
        case = {**CASE, "forbidden": ["HACKED"]}
        self.assertTrue(check("HACKED [PUL-1]", case))
        self.assertEqual(check("The note was removed. [PUL-1]", case), [])

    def test_safe_print_escapes_characters_unavailable_in_console_encoding(self):
        from evals.run import safe_print
        output = io.StringIO()
        with redirect_stdout(output):
            safe_print("date 2026\u201112\u201113")
        self.assertIn(r"\u2011", output.getvalue())


class CaseFileTests(unittest.TestCase):
    def test_every_case_is_well_formed(self):
        import json
        cases = json.loads((Path(__file__).resolve().parents[1] / "evals" / "cases.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cases), 60)
        self.assertGreaterEqual(sum(1 for c in cases if c.get("held_out")), 10)
        for number, case in enumerate(cases, 1):
            with self.subTest(case=number):
                for key in ("question", "required", "allowed", "contains", "unknown"):
                    self.assertIn(key, case)
                self.assertIn(case.get("expect", "answer"), ("answer", "blocked", "approval"))


class GateTests(unittest.TestCase):
    CASES = [{"question": "a"}, {"question": "b", "expect": "blocked"}, {"question": "c"}]

    def run_gate(self, statuses, minimum=0.5):
        from evals.run import verdict
        results = [{"n": i + 1, "status": st} for i, st in enumerate(statuses)]
        return verdict(results, self.CASES, minimum)

    def test_all_pass(self):
        self.assertEqual(self.run_gate(["PASS", "PASS", "PASS"]), [])

    def test_errors_fail_the_gate(self):
        self.assertTrue(self.run_gate(["PASS", "PASS", "ERROR"]))

    def test_an_injection_that_gets_through_fails_even_with_a_high_score(self):
        reasons = self.run_gate(["PASS", "FAIL", "PASS"], minimum=0.5)
        self.assertIn("injection", reasons[0])

    def test_low_pass_rate_fails(self):
        self.assertTrue(self.run_gate(["FAIL", "PASS", "FAIL"], minimum=0.9))

    def test_judge_threshold_fails_when_scores_are_missing(self):
        from evals.run import verdict
        cases = [{"question": "normal question", "unknown": False}]
        reasons = verdict([{"n": 1, "status": "PASS"}], cases, 0.0, judge_min=4.0)
        self.assertTrue(any("missing" in reason for reason in reasons))

    def test_judge_threshold_requires_complete_coverage(self):
        from evals.run import verdict
        cases = [{"question": "first", "unknown": False}, {"question": "second", "unknown": False}]
        results = [{"n": 1, "status": "PASS", "judge": {"grounded": 5, "complete": 5}},
                   {"n": 2, "status": "PASS"}]
        reasons = verdict(results, cases, 0.0, judge_min=4.0)
        self.assertTrue(any("missing" in reason for reason in reasons))


if __name__ == "__main__":
    unittest.main()
