import shutil
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pulse import config, tools  # noqa: E402
from pulse.connectors import local  # noqa: E402


def schema(name):
    return next(s["function"]["parameters"]["properties"] for s in tools.SCHEMAS if s["function"]["name"] == name)


class ToolTests(unittest.TestCase):
    def test_empty_filters_mean_no_filter(self):
        everything = tools.list_tickets()
        empty = tools.list_tickets(status="", owner="", overdue_only=False, moved_only=False, unowned_only=False)
        self.assertEqual(everything, empty)

    def test_bad_status_is_an_error_not_an_empty_list(self):
        self.assertIn("error", tools.list_tickets(status="Finished"))

    def test_status_is_case_insensitive(self):
        self.assertEqual({t["id"] for t in tools.list_tickets(status="blocked")}, {"PUL-1", "PUL-4"})

    def test_read_filter_is_loose_but_write_is_strict(self):
        self.assertNotIn("enum", schema("list_tickets")["status"])
        self.assertIn("enum", schema("update_ticket")["status"])


class WriteAndResetTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        shutil.copy(config.DATA / "tickets.json", folder.name)  # work on a copy, never the real data
        patcher = mock.patch.object(config, "DATA", Path(folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def status(self, ticket_id):
        return next(t["status"] for t in local.load_tickets() if t["id"] == ticket_id)

    def test_update_then_reset_restores_original(self):
        self.assertEqual(self.status("PUL-9"), "To Do")
        self.assertTrue(local.update_status("PUL-9", "Done"))
        self.assertEqual(self.status("PUL-9"), "Done")
        self.assertTrue(local.reset_tickets())
        self.assertEqual(self.status("PUL-9"), "To Do")

    def test_backup_keeps_the_first_original_after_two_updates(self):
        local.update_status("PUL-9", "Done")
        local.update_status("PUL-9", "Blocked")
        local.reset_tickets()
        self.assertEqual(self.status("PUL-9"), "To Do")

    def test_concurrent_updates_preserve_both_ticket_changes(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda item: local.update_status(*item),
                                    [("PUL-9", "Done"), ("PUL-10", "Cancelled")]))
        self.assertEqual(results, [True, True])
        self.assertEqual(self.status("PUL-9"), "Done")
        self.assertEqual(self.status("PUL-10"), "Cancelled")

    def test_reset_with_no_changes_does_nothing(self):
        self.assertFalse(local.reset_tickets())


if __name__ == "__main__":
    unittest.main()


class SearchTests(unittest.TestCase):
    def ids(self, **kwargs):
        return {t["id"] for t in tools.list_tickets(**kwargs)}

    def test_date_range_of_unfinished_tickets(self):
        self.assertEqual(self.ids(unfinished_only=True, due_from="2026-12-06", due_to="2026-12-12"),
                         {"PUL-4", "PUL-8", "PUL-17", "PUL-18"})

    def test_keyword_search(self):
        self.assertEqual(self.ids(keyword="push"), {"PUL-4"})
        self.assertEqual(self.ids(keyword="APPLE"), {"PUL-4"})

    def test_bad_date_is_an_error(self):
        self.assertIn("error", tools.list_tickets(due_from="next week"))

    def test_unknown_argument_lists_valid_ones(self):
        out = tools.call("list_tickets", {"ticket_id": "PUL-99"})
        self.assertIn("Valid arguments", out["error"])
        self.assertIn("keyword", out["error"])

    def test_unknown_tool(self):
        self.assertIn("unknown tool", tools.call("delete_everything", {})["error"])
