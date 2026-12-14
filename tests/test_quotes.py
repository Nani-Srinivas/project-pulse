"""Offline tests for the quote-based citation check."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pulse import citations, config  # noqa: E402
from pulse.agent import Agent  # noqa: E402

SOURCES = {
    "PUL-1": ['id: PUL-1 title: Payment gateway integration status: Blocked due: 2026-11-28 owner: Asha'],
    "DOC-3": ["[DOC-3] Vendor update (2026-12-04)\n- The payment vendor expects to send API keys by 2026-12-09."],
}
EVIDENCE = {"PUL-1", "DOC-3"}


def reply(content="", call=None):
    message = {"content": content}
    if call:
        name, args = call
        message["tool_calls"] = [{"id": "1", "type": "function",
                                  "function": {"name": name, "arguments": json.dumps(args)}}]
    return {"message": message, "model": "fake", "seconds": 0, "usage": {}}


class QuoteCheckTests(unittest.TestCase):
    def test_real_quotes_pass_and_are_stripped_from_the_text(self):
        answer = 'Blocked: [PUL-1]\n\nEvidence:\n[PUL-1] "Payment gateway integration"\n'
        body, quotes, issue = citations.check_quotes(answer, EVIDENCE, SOURCES)
        self.assertEqual(issue, "")
        self.assertEqual(body, "Blocked: [PUL-1]")
        self.assertEqual(quotes, [{"id": "PUL-1", "quote": "Payment gateway integration", "verified": True}])

    def test_field_quote_with_json_style_quotes_still_matches(self):
        answer = 'Blocked [PUL-1]\nEvidence:\n- [PUL-1]: "status: Blocked"'
        self.assertEqual(citations.check_quotes(answer, EVIDENCE, SOURCES)[2], "")

    def test_invented_quote_fails(self):
        answer = 'Blocked [PUL-1]\nEvidence:\n[PUL-1] "waiting on the vendor legal team"'
        issue = citations.check_quotes(answer, EVIDENCE, SOURCES)[2]
        self.assertIn("not found", issue)

    def test_quote_from_the_wrong_source_fails(self):
        answer = 'Keys due [DOC-3]\nEvidence:\n[DOC-3] "Payment gateway integration"'
        self.assertIn("not found", citations.check_quotes(answer, EVIDENCE, SOURCES)[2])

    def test_cited_id_without_a_quote_fails(self):
        answer = 'Blocked [PUL-1] and keys due [DOC-3]\nEvidence:\n[PUL-1] "Payment gateway integration"'
        self.assertIn("DOC-3", citations.check_quotes(answer, EVIDENCE, SOURCES)[2])

    def test_missing_evidence_block_fails(self):
        self.assertIn("no evidence quote", citations.check_quotes("Blocked [PUL-1]", EVIDENCE, SOURCES)[2])

    def test_tiny_quotes_do_not_count(self):
        answer = 'Blocked [PUL-1]\nEvidence:\n[PUL-1] "a"'
        self.assertIn("not found", citations.check_quotes(answer, EVIDENCE, SOURCES)[2])

    def test_i_dont_know_needs_no_quotes(self):
        self.assertEqual(citations.check_quotes("I don't know.", EVIDENCE, SOURCES)[2], "")

    def test_index_reads_tickets_and_documents(self):
        found = citations.index([{"id": "PUL-2", "title": "Onboarding screens", "owner": None},
                                 "[DOC-1] Roadmap (written 2026-11-01)"])
        self.assertIn("title: Onboarding screens", found["PUL-2"][0])
        self.assertNotIn("owner", found["PUL-2"][0])
        self.assertIn("DOC-1", found)


class AgentQuoteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for patcher in (mock.patch.object(config, "TRACES", Path(folder.name)),
                        mock.patch.object(config, "REQUIRE_QUOTES", True),
                        mock.patch("pulse.guardrails._model_check", return_value=False)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_agent(self, replies):
        with mock.patch("pulse.llm.chat", side_effect=replies) as chat:
            return Agent().ask("What is blocked?"), chat

    def test_system_prompt_asks_for_evidence_when_enabled(self):
        self.assertIn("Evidence:", Agent().messages[0]["content"])

    def test_good_answer_returns_verified_quotes_without_the_block(self):
        good = 'Blocked: [PUL-1]\nEvidence:\n[PUL-1] "Payment gateway integration"'
        result, _ = self.run_agent([reply(call=("list_tickets", {"status": "Blocked"})), reply(good)])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["text"], "Blocked: [PUL-1]")
        self.assertTrue(result["quotes"][0]["verified"])

    def test_invented_quote_is_retried_once_then_flagged(self):
        bad = 'Blocked: [PUL-1]\nEvidence:\n[PUL-1] "this text is not in the ticket"'
        result, chat = self.run_agent([reply(call=("list_tickets", {"status": "Blocked"})), reply(bad), reply(bad)])
        self.assertEqual(result["status"], "unverified")
        self.assertIn("Warning", result["text"])
        self.assertEqual(chat.call_count, 3)

    def test_retry_can_fix_a_bad_quote(self):
        bad = 'Blocked: [PUL-1]\nEvidence:\n[PUL-1] "this text is not in the ticket"'
        good = 'Blocked: [PUL-1]\nEvidence:\n[PUL-1] "Payment gateway integration"'
        result, _ = self.run_agent([reply(call=("list_tickets", {"status": "Blocked"})), reply(bad), reply(good)])
        self.assertEqual(result["status"], "ok")

    def test_id_only_mentioned_inside_another_item_has_no_quotable_source(self):
        # PUL-14 mentions PUL-1 in its note, but PUL-1 itself was never retrieved.
        answer = 'Depends on [PUL-1]\nEvidence:\n[PUL-1] "Payment gateway integration"'
        result, _ = self.run_agent([reply(call=("get_ticket", {"ticket_id": "PUL-14"})), reply(answer), reply(answer)])
        self.assertEqual(result["status"], "unverified")


if __name__ == "__main__":
    unittest.main()
