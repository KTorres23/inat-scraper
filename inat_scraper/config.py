import os
from pathlib import Path

# Base Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# Database
DB_PATH = os.getenv("INAT_DB_PATH", str(DATA_DIR / "inat_citations.db"))

# Ollama Configuration
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")

# iNaturalist API Configuration
INAT_API_BASE = "https://api.inaturalist.org/v1"
INAT_RATE_LIMIT_DELAY = 1.0  # seconds between batch requests to be gentle

# Crossref / Academic Metadata API
CROSSREF_API_BASE = "https://api.crossref.org/works"
USER_AGENT = "iNatResearchScraper/1.0 (https://github.com/inat-scraper; mailto:contact@inat-scraper.org)"
