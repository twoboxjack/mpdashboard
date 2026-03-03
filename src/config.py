"""Configuration and path management."""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

FIREFLIES_API_KEY = os.getenv("FIREFLIES_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
EXTRACTION_MODEL = os.getenv("EXTRACTION_MODEL", "claude-opus-4-6")

BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
ANALYZED_DIR = DATA_DIR / "analyzed"
INSIGHTS_FILE = DATA_DIR / "insights.json"
STATUS_FILE = DATA_DIR / "status.json"
PUBLIC_DIR = BASE_DIR / "public"

# Ensure data directories exist
RAW_DIR.mkdir(parents=True, exist_ok=True)
ANALYZED_DIR.mkdir(parents=True, exist_ok=True)
