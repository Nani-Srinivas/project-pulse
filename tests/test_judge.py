import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from evals import judge  # noqa: E402
from evals.run import verdict  # noqa: E402


def fake_reply(text):
    return {"message": {"content": text}, "model": "fake", "seconds": 0, "usage": {}}


class JudgeTests(unittest.TestCase):
    def test_parse_accepts_json_inside_text(self):
        out = judge.parse('Here you go: {"grounded": 5, "complete": 4, "reason": "ok"}')
        self.assertEqual((out["grounded"], out["complete"]), (5, 4))

    def test_parse_rejects_bad_scores(self):
        for bad in ('{"grounded": 9, "complete": 4}', '{"grounded": "5", "complete": 4}',
                    '{"grounded": true, "complete": 4}', "no json at all"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                judge.parse(bad)

    def test_judge_sends_sources_as_data_and_no_tools(self):
        with mock.patch("pulse.llm.chat", return_value=fake_reply('{"grounded":5,"complete":5,"reason":"x"}')) as chat:
            judge.judge("What is blocked?", "PUL-1", {"PUL-1": ["status: Blocked"]})
        messages, tools = chat.call_args.args
        self.assertEqual(tools, [])
        payload = json.loads(messages[1]["content"])
        self.assertIn("PUL-1: status: Blocked", payload["sources"])

    def test_judge_model_can_differ_from_the_tested_model(self):
        with mock.patch.dict("os.environ", {"JUDGE_MODEL": "other-model"}), \
                mock.patch("pulse.llm.chat", return_value=fake_reply('{"grounded":3,"complete":3}')) as chat:
            judge.judge("q", "a", {})
        self.assertEqual(chat.call_args.kwargs["model"], "other-model")

    def test_average_ignores_answers_without_scores(self):
        results = [{"judge": {"grounded": 5}}, {"judge": {"grounded": 3}}, {"status": "PASS"}]
        self.assertEqual(judge.average(results), 4)
        self.assertIsNone(judge.average([{"status": "PASS"}]))

    def test_low_judge_average_fails_the_gate(self):
        cases = [{"question": "a"}]
        results = [{"n": 1, "status": "PASS", "judge": {"grounded": 2, "complete": 5}}]
        self.assertTrue(verdict(results, cases, 0.0, judge_min=4.0))
        self.assertEqual(verdict(results, cases, 0.0, judge_min=0.0), [])


if __name__ == "__main__":
    unittest.main()
