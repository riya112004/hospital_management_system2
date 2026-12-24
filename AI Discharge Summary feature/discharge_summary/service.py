"""Application service for generating doctor-reviewable discharge summaries."""

from . import formatting as fmt
from .models import (
    AI_FIELDS,
    MEDICINE_FIELDS,
    remove_empty_fields,
    validate_ai_output,
    validate_input,
)
from .ollama_client import parse_json_response, process_with_ollama
from .prompt import generate_prompt


def generate_discharge_summary(patient_data, model=None, host=None, timeout=None):
    """Generate a validated draft; no approval or signature is performed."""
    normalized = validate_input(patient_data)

    # Supplied advice is used as written; the model only fills what is missing.
    ai_fields = [
        field
        for field in AI_FIELDS
        if not (field == "adviceAndDiet" and fmt.is_present(normalized["advice"]))
    ]
    prompt = generate_prompt(remove_empty_fields(normalized), ai_fields)
    response_text = process_with_ollama(prompt, model=model, host=host, timeout=timeout)
    ai_output = validate_ai_output(parse_json_response(response_text), ai_fields)
    ai_text = {field: _ai_text(value) for field, value in ai_output.items()}

    procedures = normalized["procedures"]
    summary = {
        "presentingComplaints": fmt.sentence(normalized["presentingComplaints"]),
        "historyAndExamination": fmt.history_and_examination(normalized),
        "finalDiagnosis": fmt.plain_list(normalized["diagnosis"]),
        "keyInvestigations": fmt.investigations(normalized["investigations"]),
        "procedures": (
            "None"
            if not fmt.is_present(procedures) or fmt.is_none_value(procedures)
            else fmt.plain_list(procedures)
        ),
        "treatmentGiven": fmt.sentence(normalized["treatmentGiven"]),
        "courseInHospital": fmt.course_in_hospital(normalized),
        "conditionAtDischarge": fmt.plain_list(normalized["conditionAtDischarge"]),
        "dischargeOutcome": fmt.plain_list(normalized["dischargeOutcome"]),
        "dischargeMedicines": [
            {field: fmt.text(item.get(field)) for field in MEDICINE_FIELDS}
            for item in (normalized["dischargeMedicines"] or [])
            if any(fmt.is_present(item.get(field)) for field in MEDICINE_FIELDS)
        ],
        "adviceAndDiet": ai_text.get("adviceAndDiet") or fmt.sentence(normalized["advice"]),
        "warningSigns": ai_text.get("warningSigns", ""),
        "followUp": fmt.plain_list(normalized["followUp"]),
        "aiSuggested": [field for field in ai_fields if ai_text.get(field)],
        "missingInfo": [],
    }
    return summary


def _ai_text(value):
    if isinstance(value, list):
        return fmt.paragraph(*value)
    return fmt.sentence(value)
