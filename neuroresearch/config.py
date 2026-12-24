"""Application configuration; in a frozen EXE, read .env beside the EXE."""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent.parent

load_dotenv(ROOT / ".env", override=False)
APP_DIR = Path(os.getenv("APPDATA", str(Path.home()))) / "NeuroResearchAI"
APP_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = APP_DIR / "research.sqlite3"
AI_MODE = os.getenv("AI_MODE", "hybrid").strip().lower()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL") or None
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b").strip()
PUBMED_EMAIL = os.getenv("PUBMED_EMAIL", "").strip()
