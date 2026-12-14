"""Calls read tools on an MCP server over stdio. Writes never go through here."""
import asyncio
import json
import os
import shlex
import sys

from . import config

# Only these variables reach the server process, so unrelated secrets (such as model API keys) do not.
PASS_THROUGH = ("PATH", "SYSTEMROOT", "TODAY", "TICKET_SOURCE", "JIRA_URL", "JIRA_EMAIL", "JIRA_API_TOKEN",
                "JIRA_PROJECT", "PYTHONPATH")
OWN_SERVER_ONLY = ("DOC_SOURCES", "NOTION_TOKEN", "NOTION_DATABASE_ID", "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD",
                   "GMAIL_LABEL")  # connector settings go only to this repo's own server, never to a third-party one
TIMEOUT = 30


def server_command() -> list:
    if config.MCP_SERVER:
        return shlex.split(config.MCP_SERVER)
    return [sys.executable, str(config.ROOT / "mcp_server.py")]


def server_environment() -> dict:
    allowed = PASS_THROUGH + (() if config.MCP_SERVER else OWN_SERVER_ONLY)
    env = {k: os.environ[k] for k in allowed if k in os.environ}
    env["TODAY"] = config.TODAY
    if not config.MCP_SERVER:
        env["PYTHON_DOTENV_DISABLED"] = "1"
    return env


async def _call(name: str, args: dict):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    command = server_command()
    params = StdioServerParameters(command=command[0], args=command[1:], env=server_environment())
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, args)
    text = "".join(c.text for c in result.content if getattr(c, "type", "") == "text")
    if result.isError:
        return {"error": f"MCP tool {name} failed: {text[:300]}"}
    return json.loads(text)


def call(name: str, args: dict):
    return asyncio.run(asyncio.wait_for(_call(name, args), TIMEOUT))
