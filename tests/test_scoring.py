import sys
import unittest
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


if __name__ == "__main__":
    unittest.main()
