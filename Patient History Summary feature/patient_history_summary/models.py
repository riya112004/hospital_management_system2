"""Validation and missing-data detection for patient history summaries."""

import json
from collections.abc import Mapping


class PatientHistorySummaryError(Exception):
    """Raised when patient history input or summary generation fails."""


class InputValidationError(PatientHistorySummaryError):
    """Raised when a payload cannot be represented as JSON data."""


class AIProcessingError(PatientHistorySummaryError):
    """Raised when Ollama returns an unusable summary."""


def validate_input(data):
    """Accept any JSON-compatible shape without requiring specific patient fields."""
    try:
        json.dumps(data, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise InputValidationError("Patient history must contain valid JSON data.") from exc
    return data


def validate_ai_output(data):
    """Validate required summary text while preserving any dynamic model fields."""
    if not isinstance(data, Mapping):
        raise AIProcessingError("AI response must be a JSON object.")

    summary = data.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise AIProcessingError("AI response must contain a non-empty summary.")

    return {"summary": summary.strip()}


def remove_empty_values(value):
    """Drop null, blank-text, and empty-container values without mutating input."""
    if isinstance(value, Mapping):
        return {
            key: cleaned
            for key, item in value.items()
            if not _is_empty(item)
            for cleaned in (remove_empty_values(item),)
            if not _is_empty(cleaned)
        }
    if isinstance(value, list):
        return [
            cleaned
            for item in value
            if not _is_empty(item)
            for cleaned in (remove_empty_values(item),)
            if not _is_empty(cleaned)
        ]
    return value


def _is_empty(value):
    return (
        value is None
        or (isinstance(value, str) and not value.strip())
        or value == []
        or value == {}
    )


