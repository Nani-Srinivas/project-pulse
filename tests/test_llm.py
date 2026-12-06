"""Offline tests for provider selection and retries. No network is used."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pulse import config, llm  # noqa: E402

GOOD = {"model": "m", "choices": [{"message": {"content": "hi"}}]}


class Fake:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self.ok = status, status < 400
        self._body, self.headers, self.text = body or GOOD, headers or {}, "error text"

    def json(self):
        return self._body


class ProviderTests(unittest.TestCase):
    def use(self, provider, keys=None):
        for patcher in (mock.patch.object(config, "PROVIDER", provider),
                        mock.patch.object(config, "KEYS", keys or {}),
                        mock.patch.object(config, "MODEL", "test-model")):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_groq_url_key_and_model(self):
        self.use("groq", {"groq": "secret"})
        with mock.patch("requests.post", return_value=Fake()) as post:
            llm.chat([], [])
        self.assertEqual(post.call_args.args[0], "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(post.call_args.kwargs["headers"], {"Authorization": "Bearer secret"})
        self.assertEqual(post.call_args.kwargs["json"]["model"], "test-model")

    def test_ollama_sends_no_key(self):
        self.use("ollama")
        with mock.patch("requests.post", return_value=Fake()) as post:
            llm.chat([], [])
        self.assertEqual(post.call_args.kwargs["headers"], {})

    def test_missing_key_message(self):
        self.use("groq", {"groq": None})
        with self.assertRaisesRegex(llm.LLMError, "GROQ_API_KEY"):
            llm.chat([], [])

    def test_unknown_provider(self):
        self.use("nope")
        with self.assertRaises(llm.LLMError):
            llm.chat([], [])

    def test_waits_for_retry_after_then_succeeds(self):
        self.use("groq", {"groq": "k"})
        replies = [Fake(429, headers={"retry-after": "2"}), Fake()]
        with mock.patch("requests.post", side_effect=replies), mock.patch("time.sleep") as sleep:
            self.assertEqual(llm.chat([], [])["message"]["content"], "hi")
        sleep.assert_called_once_with(2.0)

    def test_long_wait_means_daily_limit_so_stop(self):
        self.use("groq", {"groq": "k"})
        with mock.patch("requests.post", return_value=Fake(429, headers={"retry-after": "3600"})) as post:
            with mock.patch("time.sleep"), self.assertRaises(llm.LLMError):
                llm.chat([], [])
        self.assertEqual(post.call_count, 1)


if __name__ == "__main__":
    unittest.main()
