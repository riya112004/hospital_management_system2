"""Input and output contracts for discharge summary generation."""

from collections.abc import Mapping


INPUT_FIELDS = (
    "age",
    "gender",
    "knownAllergies",
    "admissionDate",
    "dischargeDate",
    "dischargeOutcome",
    "presentingComplaints",
    "pastMedicalHistory",
    "examinationFindings",
    "diagnosis",
    "vitalsAtAdmission",
    "vitalsAtDischarge",
    "investigations",
    "treatmentGiven",
    "procedures",
    "courseInHospital",
    "conditionAtDischarge",
    "dischargeMedicines",
    "advice",
    "followUp",
    "additionalNotes",
)

MEDICINE_FIELDS = (
    "name",
    "dosage",
    "frequency",
    "duration",
    "instructions",
)

OUTPUT_KEYS = (
    "presentingComplaints",
    "historyAndExamination",
    "finalDiagnosis",
    "keyInvestigations",
    "procedures",
    "treatmentGiven",
    "courseInHospital",
    "conditionAtDischarge",
    "dischargeOutcome",
    "dischargeMedicines",
    "adviceAndDiet",
    "warningSigns",
    "followUp",
    "aiSuggested",
    "missingInfo",
)

# The only sections the model writes; every other section comes from source data.
AI_FIELDS = ("adviceAndDiet", "warningSigns")


class DischargeSummaryError(Exception):
    """Raised when input, model processing, or output validation fails."""


class InputValidationError(DischargeSummaryError):
    """Raised when a frontend payload does not match the input contract."""


class AIProcessingError(DischargeSummaryError):
    """Raised when Ollama or its generated response cannot be used."""


def validate_input(data):
    """Validate and copy input while allowing optional fields to be absent."""
    if not isinstance(data, Mapping):
        raise InputValidationError("Input must be a JSON object.")

    unexpected = set(data) - set(INPUT_FIELDS)
    if unexpected:
        raise InputValidationError(
            "Unsupported input field(s): " + ", ".join(sorted(unexpected))
        )

    normalized = {field: data.get(field) for field in INPUT_FIELDS}

    for field in ("knownAllergies", "procedures", "treatmentGiven"):
        value = normalized[field]
        if value is not None and not isinstance(value, (str, list, dict)):
            raise InputValidationError(
                f"Input field '{field}' must be text, an array, an object, or null."
            )

    for field in ("investigations", "dischargeMedicines"):
        value = normalized[field]
        if value is None:
            continue
        if not isinstance(value, list):
            raise InputValidationError(f"Input field '{field}' must be an array or null.")
        expected_fields = ("name", "result") if field == "investigations" else MEDICINE_FIELDS
        normalized_items = []
        for index, item in enumerate(value):
            if not isinstance(item, Mapping):
                raise InputValidationError(
                    f"Input field '{field}[{index}]' must be a JSON object."
                )
            extra = set(item) - set(expected_fields)
            if extra:
                raise InputValidationError(
                    f"Unsupported field(s) in '{field}[{index}]': "
                    + ", ".join(sorted(extra))
                )
            normalized_item = {key: item.get(key) for key in expected_fields}
            for key, item_value in normalized_item.items():
                if item_value is not None and (
                    not isinstance(item_value, (str, int, float))
                    or isinstance(item_value, bool)
                ):
                    raise InputValidationError(
                        f"Input field '{field}[{index}].{key}' must be text, a number, or null."
                    )
            normalized_items.append(normalized_item)
        normalized[field] = normalized_items

    for field in ("vitalsAtAdmission", "vitalsAtDischarge"):
        value = normalized[field]
        if value is not None and (
            not isinstance(value, (str, int, float, list, dict))
            or isinstance(value, bool)
        ):
            raise InputValidationError(
                f"Input field '{field}' must be a JSON value or null."
            )

    for field in INPUT_FIELDS:
        if field in (
            "knownAllergies",
            "vitalsAtAdmission",
            "vitalsAtDischarge",
            "investigations",
            "dischargeMedicines",
            "procedures",
            "treatmentGiven",
        ):
            continue
        value = normalized[field]
        if value is not None and (
            not isinstance(value, (str, int, float)) or isinstance(value, bool)
        ):
            raise InputValidationError(
                f"Input field '{field}' must be text, a number, or null."
            )

    return normalized


def remove_empty_fields(value):
    """Remove null, blank-text, and empty-container values without mutating input."""
    if isinstance(value, Mapping):
        return {
            key: filtered
            for key, item in value.items()
            if not _is_missing(item)
            for filtered in (remove_empty_fields(item),)
            if not _is_missing(filtered)
        }
    if isinstance(value, list):
        return [
            filtered
            for item in value
            if not _is_missing(item)
            for filtered in (remove_empty_fields(item),)
            if not _is_missing(filtered)
        ]
    return value


def validate_ai_output(data, fields):
    """Check that the model returned text for each requested field; extra keys are ignored."""
    if not isinstance(data, Mapping):
        raise AIProcessingError("AI response must be a JSON object.")
    missing = [field for field in fields if field not in data]
    if missing:
        raise AIProcessingError("AI response is missing: " + ", ".join(missing))
    validated = {}
    for field in fields:
        value = data[field]
        if isinstance(value, str) or (
            isinstance(value, list) and all(isinstance(item, str) for item in value)
        ):
            validated[field] = value
        else:
            raise AIProcessingError(f"AI response field '{field}' must be text.")
    return validated


def _is_missing(value):
    return (
        value is None
        or (isinstance(value, str) and not value.strip())
        or value == []
        or value == {}
    )
