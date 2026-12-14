"""Starts the real MCP server over stdio. Skipped when the mcp package is not installed."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pulse import config, tools  # noqa: E402

try:
    import mcp  # noqa: F401
    HAVE_MCP = True
except ImportError:
    HAVE_MCP = False


@unittest.skipUnless(HAVE_MCP, "pip install -r requirements-optional.txt")
class McpTests(unittest.TestCase):
    def setUp(self):
        for patcher in (mock.patch.object(config, "TOOL_TRANSPORT", "mcp"),
                        mock.patch.object(config, "TODAY", "2026-12-05")):
            patcher.start()
            self.addCleanup(patcher.stop)

    def local(self, name, args):
        with mock.patch.object(config, "TOOL_TRANSPORT", "local"):
            return tools.call(name, args)

    def test_list_tickets_matches_local_results(self):
        args = {"status": "Blocked"}
        self.assertEqual(tools.call("list_tickets", args), self.local("list_tickets", args))

    def test_overdue_uses_the_same_today(self):
        ids = [t["id"] for t in tools.call("list_tickets", {"overdue_only": True})]
        self.assertEqual(ids, ["PUL-1", "PUL-6", "PUL-9"])

    def test_get_ticket_and_documents(self):
        self.assertEqual(tools.call("get_ticket", {"ticket_id": "PUL-1"})["title"], "Payment gateway integration")
        self.assertTrue(any("[DOC-3]" in d for d in tools.call("read_documents", {"keyword": "vendor"})))

    def test_wrong_arguments_still_get_the_helpful_error(self):
        self.assertIn("unknown argument", tools.call("list_tickets", {"colour": "red"})["error"])

    def test_writes_never_go_to_mcp(self):
        with mock.patch("pulse.mcp_client.call") as remote, \
                mock.patch("pulse.connectors.local.update_status", return_value=True):
            tools.call("update_ticket", {"ticket_id": "PUL-9", "status": "Done"})
        remote.assert_not_called()

    def test_model_api_keys_are_not_passed_to_the_server(self):
        from pulse import mcp_client
        self.assertNotIn("GROQ_API_KEY", mcp_client.PASS_THROUGH)
        self.assertNotIn("OPENROUTER_API_KEY", mcp_client.PASS_THROUGH)

    def test_owned_server_gets_only_connector_secrets_and_skips_dotenv(self):
        from pulse import mcp_client
        env = {
            "PATH": "path",
            "GROQ_API_KEY": "model-secret",
            "NOTION_TOKEN": "notion-secret",
        }
        with mock.patch.object(config, "MCP_SERVER", ""), mock.patch.dict("os.environ", env, clear=True):
            child_env = mcp_client.server_environment()
        self.assertEqual(child_env["NOTION_TOKEN"], "notion-secret")
        self.assertEqual(child_env["PYTHON_DOTENV_DISABLED"], "1")
        self.assertNotIn("GROQ_API_KEY", child_env)

    def test_external_server_does_not_get_own_connector_secrets(self):
        from pulse import mcp_client
        env = {"PATH": "path", "NOTION_TOKEN": "notion-secret"}
        with mock.patch.object(config, "MCP_SERVER", "custom-mcp"), mock.patch.dict("os.environ", env, clear=True):
            child_env = mcp_client.server_environment()
        self.assertNotIn("NOTION_TOKEN", child_env)
        self.assertNotIn("PYTHON_DOTENV_DISABLED", child_env)


if __name__ == "__main__":
    unittest.main()
