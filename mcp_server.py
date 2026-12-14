"""Read-only MCP server for Project Pulse (stdio).

Exposes list_tickets, get_ticket and read_documents. There is no write tool on purpose: changes stay in the
app, behind the user's approval. TICKET_SOURCE=jira makes this server read Jira instead of the sample data.

Run by hand:  python mcp_server.py
Use from Pulse:  TOOL_TRANSPORT=mcp  (Pulse starts this server itself)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from mcp.server.fastmcp import FastMCP  # noqa: E402

from pulse import tools  # noqa: E402

server = FastMCP("pulse")


@server.tool()
def list_tickets(status: str = "", owner: str = "", overdue_only: bool = False, moved_only: bool = False,
                 unowned_only: bool = False, unfinished_only: bool = False, due_from: str = "",
                 due_to: str = "", keyword: str = "") -> str:
    """List tickets. Filters combine. Empty values mean no filter. Dates are YYYY-MM-DD."""
    return json.dumps(tools.list_tickets(status, owner, overdue_only, moved_only, unowned_only,
                                         unfinished_only, due_from, due_to, keyword))


@server.tool()
def get_ticket(ticket_id: str) -> str:
    """Get one ticket by id."""
    return json.dumps(tools.get_ticket(ticket_id))


@server.tool()
def read_documents(keyword: str = "") -> str:
    """Read roadmap, meeting notes, vendor updates and risks. Keyword is optional."""
    return json.dumps(tools.read_documents(keyword))


if __name__ == "__main__":
    server.run()  # stdio
