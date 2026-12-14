import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pulse import config, tracing  # noqa: E402


class TracingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for patcher in (mock.patch.object(config, "TRACES", self.folder),
                        mock.patch.object(config, "LANGSMITH_API_KEY", "")):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_local_file_is_always_written(self):
        tracing.log("model", model="fake")
        row = json.loads((self.folder / "trace.jsonl").read_text().splitlines()[0])
        self.assertEqual((row["event"], row["model"]), ("model", "fake"))

    def test_nothing_is_exported_without_a_key(self):
        with mock.patch("pulse.tracing._client") as client:
            tracing.log("model", model="fake")
        client.assert_not_called()

    def test_events_are_exported_when_a_key_is_set(self):
        fake = mock.Mock()
        with mock.patch.object(config, "LANGSMITH_API_KEY", "key"), \
                mock.patch.object(config, "LANGSMITH_INCLUDE_CONTENT", True), \
                mock.patch("pulse.tracing._client", return_value=fake):
            tracing.log("tool", name="list_tickets", result="[...]")
        kwargs = fake.create_run.call_args.kwargs
        self.assertEqual((kwargs["name"], kwargs["run_type"]), ("tool", "tool"))
        self.assertEqual(kwargs["inputs"]["result"], "[...]")

    def test_content_is_withheld_by_default(self):
        fake = mock.Mock()
        with mock.patch.object(config, "LANGSMITH_API_KEY", "key"), \
                mock.patch.object(config, "LANGSMITH_INCLUDE_CONTENT", False), \
                mock.patch("pulse.tracing._client", return_value=fake):
            tracing.log("tool", name="read_documents", result="private page text", args="query")
        inputs = fake.create_run.call_args.kwargs["inputs"]
        self.assertEqual(inputs["result"], "<withheld>")
        self.assertEqual(inputs["args"], "<withheld>")

    def test_real_data_sources_do_not_export_contents(self):
        fake = mock.Mock()
        with mock.patch.object(config, "LANGSMITH_API_KEY", "key"), mock.patch.object(config, "SOURCE", "jira"), \
                mock.patch.object(config, "LANGSMITH_INCLUDE_CONTENT", True), \
                mock.patch("pulse.tracing._client", return_value=fake):
            tracing.log("tool", name="list_tickets", result="secret ticket text", args="{}")
        inputs = fake.create_run.call_args.kwargs["inputs"]
        self.assertEqual(inputs["result"], "<withheld>")
        self.assertEqual(inputs["name"], "list_tickets")

    def test_external_documents_are_withheld_with_local_tickets(self):
        fake = mock.Mock()
        with mock.patch.object(config, "LANGSMITH_API_KEY", "key"), \
                mock.patch.object(config, "SOURCE", "local"), \
                mock.patch.object(config, "DOC_SOURCES", ["local", "notion"]), \
                mock.patch.object(config, "LANGSMITH_INCLUDE_CONTENT", True), \
                mock.patch("pulse.tracing._client", return_value=fake):
            tracing.log("tool", name="read_documents", result="private Notion text", issue="quoted text")
        inputs = fake.create_run.call_args.kwargs["inputs"]
        self.assertEqual(inputs["result"], "<withheld>")
        self.assertEqual(inputs["issue"], "<withheld>")

    def test_a_broken_exporter_never_breaks_logging(self):
        with mock.patch.object(config, "LANGSMITH_API_KEY", "key"), \
                mock.patch("pulse.tracing._client", side_effect=RuntimeError("no network")):
            tracing.log("model", model="fake")
        self.assertTrue((self.folder / "trace.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
