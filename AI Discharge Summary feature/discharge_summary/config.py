"""Central configuration for the discharge summary feature."""

import os
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from model_config import MODEL_DEFAULTS, get_model

OLLAMA_HOST = "http://localhost:11434"
OLLAMA_MODEL = MODEL_DEFAULTS["OLLAMA_MODEL"]
OLLAMA_TIMEOUT_SECONDS = 120.0
OLLAMA_CHAT_ENDPOINT = "/api/chat"
OLLAMA_RESPONSE_FORMAT = "json"
OLLAMA_THINK = False
OLLAMA_STREAM = False
OLLAMA_TEMPERATURE = 0.1

API_HOST = "127.0.0.1"
API_PORT = 8000
API_ENDPOINT_PATH = "/api/discharge-summary"
MAX_REQUEST_BYTES = 1_048_576
MAX_ERROR_DETAIL_LENGTH = 500


def get_ollama_host(override=None):
    """Return the Ollama host, allowing an argument or environment override."""
    return (override or os.environ.get("OLLAMA_HOST") or OLLAMA_HOST).rstrip("/")


def get_ollama_model(override=None):
    """Return the model tag, allowing an argument or environment override."""
    return override or get_model("OLLAMA_MODEL") or OLLAMA_MODEL


def get_ollama_timeout(override=None):
    """Return a positive Ollama request timeout in seconds."""
    value = override
    if value is None:
        value = os.environ.get(
            "OLLAMA_TIMEOUT_SECONDS",
            str(OLLAMA_TIMEOUT_SECONDS),
        )
    try:
        timeout = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("OLLAMA_TIMEOUT_SECONDS must be a positive number.") from exc
    if timeout <= 0:
        raise ValueError("OLLAMA_TIMEOUT_SECONDS must be a positive number.")
    return timeout


def get_api_host():
    """Return the address used by the local frontend API."""
    return os.environ.get("DISCHARGE_SUMMARY_HOST") or API_HOST


def get_api_port():
    """Return a valid port for the frontend API."""
    value = os.environ.get("DISCHARGE_SUMMARY_PORT", str(API_PORT))
    try:
        port = int(value)
    except ValueError as exc:
        raise ValueError(
            "DISCHARGE_SUMMARY_PORT must be an integer from 1 through 65535."
        ) from exc
    if not 0 < port < 65536:
        raise ValueError(
            "DISCHARGE_SUMMARY_PORT must be an integer from 1 through 65535."
        )
    return port


def get_cors_origins():
    """Return explicitly allowed cross-origin frontend origins."""
    return {
        origin.strip()
        for origin in os.environ.get("DISCHARGE_SUMMARY_CORS_ORIGINS", "").split(",")
        if origin.strip()
    }
