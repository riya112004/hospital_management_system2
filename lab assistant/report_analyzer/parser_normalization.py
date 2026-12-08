import math
import re
import unicodedata
import lab_config
from .models import StructuredLabReport, StructuredLabResult, UnclearLabValue
from .ranges import (
    _match_qualitative_term,
    _normalize_key,
    _parse_reference_range,
    _qualitative_reference,
    _RANGE_NUMBER,
)
def _clean_report_test_name(value: str) -> str:
    normalized_name = unicodedata.normalize("NFKC", value)
    cleaned = re.sub(
        lab_config.TEST_NAME_EDGE_PUNCTUATION_PATTERN,
        "",
        normalized_name,
    )
    display_name = re.sub(
        lab_config.TEST_NAME_WORD_BOUNDARY_PATTERN,
        " ",
        cleaned,
    )
    key = _normalize_key(display_name)
    return lab_config.TEST_NAME_DISPLAY_ALIASES.get(
        key,
        lab_config.TEST_NAME_ALIASES.get(key, display_name),
    )

def _normalize_report_unit(
    value: str | None, test_name: str | None = None
) -> str | None:
    if value is None:
        return None
    normalized_key = _normalize_key(value)
    canonical_test = lab_config.TEST_NAME_ALIASES.get(
        _normalize_key(test_name or ""), test_name
    )
    test_alias = (normalized_key, _normalize_key(canonical_test or ""))
    if test_alias in lab_config.TEST_SPECIFIC_UNIT_ALIASES:
        return lab_config.TEST_SPECIFIC_UNIT_ALIASES[test_alias]
    return lab_config.UNIT_ALIASES.get(normalized_key, value.strip()) or None

def _normalize_result_method(
    test_name: str, method: str | None
) -> tuple[str, str | None]:
    cleaned = _clean_report_test_name(test_name)
    inferred_method = lab_config.METHOD_NAME_ALIASES.get(_normalize_key(test_name))
    return cleaned, method or inferred_method

def _is_known_report_unit(value: str | None) -> bool:
    if value is None:
        return True
    if value.strip() in lab_config.PERCENT_UNITS:
        return True
    return _normalize_key(value) in lab_config.KNOWN_REPORT_UNITS

def _normalize_structured_report(
    report: StructuredLabReport,
) -> StructuredLabReport:
    no_result_tests = [
        _clean_report_test_name(name) for name in report.no_result_tests
    ]
    results: list[StructuredLabResult] = []
    unclear_values = [
        item.model_copy(update={"test_name": _clean_report_test_name(item.test_name)})
        for item in report.unclear_values
    ]

    for item in report.results:
        printed_name = item.printed_name or item.test_name
        printed_value = item.printed_value if item.printed_value is not None else str(item.value)
        printed_unit = item.printed_unit if item.printed_unit is not None else item.unit
        test_name, method = _normalize_result_method(printed_name, item.method)
        if _is_missing_report_value(item.value):
            no_result_tests.append(test_name)
            continue

        unit = _normalize_report_unit(printed_unit, test_name)
        unit_unclear = item.unit_unclear or not _is_known_report_unit(unit)
        unit_note = (
            f"The unit for {test_name} needs manual review."
            if unit_unclear
            else None
        )
        if unit_unclear:
            unclear_values.append(
                UnclearLabValue(
                    test_name=test_name,
                    value=f"{item.value} {printed_unit}".strip(),
                    reason=lab_config.ASSESSMENT_NOTES["unit_unclear"],
                )
            )
            unit = None
        value = str(item.value)
        unclear_entry: UnclearLabValue | None = None
        if _qualitative_reference(item.reference_range) is not None:
            corrected, was_corrected = _match_qualitative_term(value)
            if corrected is not None:
                if was_corrected:
                    unclear_entry = UnclearLabValue(
                        test_name=test_name,
                        original=value,
                        corrected=corrected,
                        reason=lab_config.ASSESSMENT_NOTES["ocr_correction"],
                    )
                value = corrected
            else:
                unclear_entry = UnclearLabValue(
                    test_name=test_name,
                    original=value,
                    reason=lab_config.ASSESSMENT_NOTES["unreadable_value"],
                )
        results.append(
            item.model_copy(
                update={
                    "test_name": test_name,
                    "printed_name": printed_name,
                    "printed_value": printed_value,
                    "value": value,
                    "unit": unit,
                    "printed_unit": printed_unit,
                    "unit_unclear": unit_unclear,
                    "unit_note": unit_note,
                    "method": method,
                    "reference_range": _normalize_report_range(item.reference_range),
                }
            )
        )
        if unclear_entry is not None:
            unclear_values.append(unclear_entry)

    reported_keys = {_normalize_key(item.test_name) for item in results}
    unique_no_results: list[str] = []
    seen_no_results: set[str] = set()
    for test_name in no_result_tests:
        key = _normalize_key(test_name)
        if key and key not in reported_keys and key not in seen_no_results:
            unique_no_results.append(test_name)
            seen_no_results.add(key)
    return report.model_copy(
        update={
            "results": results,
            "unclear_values": unclear_values,
            "no_result_tests": unique_no_results,
        }
    )

def _is_missing_report_value(value: str | int | float | None) -> bool:
    if value is None:
        return True
    if not isinstance(value, str):
        return isinstance(value, float) and not math.isfinite(value)
    cleaned = value.strip()
    if not cleaned:
        return True
    if cleaned in {"-", "—", "–"}:
        return True
    normalized = re.sub(r"[^a-z]", "", value.casefold())
    return normalized in lab_config.MISSING_REPORT_VALUES

def _normalize_report_range(value: str | None) -> str | None:
    if value is None:
        return None
    parsed = _parse_reference_range(value)
    if parsed:
        if re.fullmatch(
            rf"\s*{_RANGE_NUMBER}\s*(?:-|–|—|to)\s*{_RANGE_NUMBER}\s*",
            value,
            re.IGNORECASE,
        ):
            return value.strip()
        return parsed.display
    qualitative = _qualitative_reference(value)
    if qualitative:
        if qualitative[0] == qualitative[1]:
            return qualitative[0]
        return f"{qualitative[0]}-{qualitative[1]}"
    return value.strip() or None
