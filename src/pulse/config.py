import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
TRACES = ROOT / "traces"
MEMORY = Path(os.environ.get("MEMORY_FILE", ROOT / "memory.json"))  # notes the user saved on purpose
load_dotenv(ROOT / ".env")

# Fixed "today" so eval results don't change from day to day.
TODAY = os.environ.get("TODAY", "2026-12-05")
MODEL = os.environ.get("MODEL", "openrouter/free")
PROVIDER = os.environ.get("PROVIDER", "openrouter")  # "openrouter", "groq" or "ollama"
KEYS = {
    "openrouter": os.environ.get("OPENROUTER_API_KEY"),
    "groq": os.environ.get("GROQ_API_KEY"),
}
SOURCE = os.environ.get("TICKET_SOURCE", "local")  # "local" or "jira"
# Where documents come from: any of local, notion, gmail (comma separated). Notion and Gmail are read-only and optional.
DOC_SOURCES = [s.strip() for s in os.environ.get("DOC_SOURCES", "local").split(",") if s.strip()]
TOOL_TRANSPORT = os.environ.get("TOOL_TRANSPORT", "local")  # "local" or "mcp" (read tools only)
MCP_SERVER = os.environ.get("MCP_SERVER", "")  # command for an MCP server; empty uses mcp_server.py in this repo
LANGSMITH_API_KEY = os.environ.get("LANGSMITH_API_KEY", "")  # optional: also send traces to LangSmith
LANGSMITH_PROJECT = os.environ.get("LANGSMITH_PROJECT", "project-pulse")
LANGSMITH_INCLUDE_CONTENT = os.environ.get("LANGSMITH_INCLUDE_CONTENT", "0") == "1"
MAX_STEPS = 6
# When on, every cited id must come with a quote that really appears in that source.
REQUIRE_QUOTES = os.environ.get("REQUIRE_QUOTES", "0") == "1"
