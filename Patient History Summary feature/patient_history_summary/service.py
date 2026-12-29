"""Application service for generating doctor-reviewable patient history summaries."""

from discharge_summary.models import DischargeSummaryError
from discharge_summary.ollama_client import parse_json_response, process_with_ollama

from .models import (
    AIProcessingError,
    remove_empty_values,
    validate_ai_output,
    validate_input,
)
from .prompt import generate_prompt


def generate_patient_history_summary(patient_data, model=None, host=None, timeout=None):
    """Summarize available facts and omit missing fields from the result."""
    patient_data = remove_empty_values(validate_input(patient_data))
    if not patient_data:
        return {"summary": ""}

    prompt = generate_prompt(patient_data)
    try:
        response_text = process_with_ollama(
            prompt,
            model=model,
            host=host,
            timeout=timeout,
        )
        ai_output = validate_ai_output(parse_json_response(response_text))
    except DischargeSummaryError as exc:
        raise AIProcessingError(str(exc)) from exc

    return ai_output
