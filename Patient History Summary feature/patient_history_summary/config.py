"""Configuration shared with the discharge summary Ollama integration."""

import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]
DISCHARGE_SUMMARY_DIR = ROOT_DIR / "AI Discharge Summary feature"
for directory in (ROOT_DIR, DISCHARGE_SUMMARY_DIR):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))

from discharge_summary.config import (
    MAX_REQUEST_BYTES,
    get_api_host,
    get_api_port,
    get_cors_origins,
    get_ollama_host,
    get_ollama_model,
    get_ollama_timeout,
)


API_ENDPOINT_PATH = "/api/patient-history-summary"
