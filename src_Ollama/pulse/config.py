import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
TRACES = ROOT / "traces"
load_dotenv(ROOT / ".env")

# Fixed "today" so eval results don't change from day to day.
TODAY = os.environ.get("TODAY", "2026-12-05")
MODEL = os.environ.get("MODEL", "openrouter/free")
API_KEY = os.environ.get("OPENROUTER_API_KEY")
PROVIDER = os.environ.get("PROVIDER", "openrouter")  # "openrouter" or "ollama"
SOURCE = os.environ.get("TICKET_SOURCE", "local")  # "local" or "jira"
MAX_STEPS = 6
