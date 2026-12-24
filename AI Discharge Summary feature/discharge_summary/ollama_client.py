"""Ollama HTTP client and response JSON parsing."""

import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .config import (
    MAX_ERROR_DETAIL_LENGTH,
    OLLAMA_CHAT_ENDPOINT,
    OLLAMA_RESPONSE_FORMAT,
    OLLAMA_STREAM,
    OLLAMA_TEMPERATURE,
    OLLAMA_THINK,
    get_ollama_host,
    get_ollama_model,
    get_ollama_timeout,
)
from .models import AIProcessingError


def process_with_ollama(prompt, model=None, host=None, timeout=None):
    """Send a non-streaming JSON-mode chat request to a local Ollama server."""
    try:
        selected_model = get_ollama_model(model)
        selected_host = get_ollama_host(host)
        selected_timeout = get_ollama_timeout(timeout)
    except ValueError as exc:
        raise AIProcessingError(str(exc)) from exc
    payload = {
        "model": selected_model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": OLLAMA_STREAM,
        "format": OLLAMA_RESPONSE_FORMAT,
        "think": OLLAMA_THINK,
        "options": {"temperature": OLLAMA_TEMPERATURE},
    }
    request = Request(
        selected_host + OLLAMA_CHAT_ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=selected_timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        if detail:
            try:
                error_payload = json.loads(detail)
            except json.JSONDecodeError:
                pass
            else:
                if isinstance(error_payload, dict) and isinstance(error_payload.get("error"), str):
                    detail = error_payload["error"]
            detail = detail[:MAX_ERROR_DETAIL_LENGTH]
        raise AIProcessingError(
            f"Ollama returned HTTP {exc.code} while generating the summary."
            + (f": {detail}" if detail else "")
        ) from exc
    except URLError as exc:
        raise AIProcessingError(
            "Could not connect to Ollama. Confirm that Ollama is running and the model is available."
        ) from exc
    except (TimeoutError, OSError) as exc:
        raise AIProcessingError("Ollama request failed or timed out.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AIProcessingError("Ollama returned an invalid response.") from exc

    try:
        content = body["message"]["content"]
    except (TypeError, KeyError) as exc:
        raise AIProcessingError("Ollama response did not contain message content.") from exc
    if not isinstance(content, str):
        raise AIProcessingError("Ollama response content must be text.")
    return content


def parse_json_response(response_text):
    """Parse model JSON, tolerating Qwen think tags and a single code fence."""
    if not isinstance(response_text, str):
        raise AIProcessingError("AI response must be text.")
    cleaned = re.sub(r"<think>.*?</think>", "", response_text, flags=re.IGNORECASE | re.DOTALL).strip()
    fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.IGNORECASE | re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        result = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AIProcessingError("AI response was not valid JSON.") from exc
    if not isinstance(result, dict):
        raise AIProcessingError("AI response must be a JSON object.")
    return result
