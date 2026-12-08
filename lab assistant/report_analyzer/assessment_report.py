import lab_config
from .models import LabResultInput
from .ranges import _normalize_key
from .assessment_results import _process_results


def _normalize_patient_sex(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = lab_config.SEX_WORDS.get(value.strip().casefold())
    supported_sexes = {
        lab_config.PATIENT_SEX_VALUES[0],
        lab_config.PATIENT_SEX_VALUES[1],
    }
    return normalized if normalized in supported_sexes else None


def _create_submission(
    *,
    patient_age: int | None,
    patient_sex: str | None,
    results: list[LabResultInput],
    unclear_values: list[dict] | None = None,
    no_result_tests: list[str] | None = None,
) -> dict:
    processed = _process_results(results, patient_age, patient_sex)
    report_unclear_values = list(unclear_values or [])
    for result in processed:
        if not result.get("unit_unclear"):
            continue
        reason = lab_config.ASSESSMENT_NOTES["unit_unclear"]
        matching = next(
            (
                item for item in report_unclear_values
                if _normalize_key(str(item.get("test_name") or ""))
                == _normalize_key(str(result.get("test_name") or ""))
                and item.get("reason") == reason
            ),
            None,
        )
        if matching is None:
            report_unclear_values.append(
                {
                    "test_name": result["test_name"],
                    "value": (
                        f"{result.get('value')} "
                        f"{result.get('printed_unit') or result.get('unit') or ''}"
                    ).strip(),
                    "reason": reason,
                }
            )
    return {
        "results": processed,
        "unclear_values": report_unclear_values,
        "no_result_tests": no_result_tests or [],
    }
