import re
from difflib import SequenceMatcher
import lab_config
from .models import LabResultInput
from .parser import (
    _analyte_key,
    _is_known_report_unit,
    _normalize_report_range,
    _normalize_report_unit,
    _normalize_result_method,
)
from .ranges import (
    _applicable_reference_groups,
    _classify_against_groups,
    _classify_banded_value,
    _has_configured_range_separator,
    _match_qualitative_term,
    _normalize_key,
    _numeric_span,
    _numeric_value,
    _parse_banded_reference_groups,
    _parse_reference_groups,
    _parse_reference_range,
    _qualitative_reference,
    _qualitative_scale,
    _reference_text,
    flag_result,
)
def _display_reference_group(group: dict) -> str:
    low, high = group["low"], group["high"]
    if low is not None and high is not None:
        return f"{low:g}-{high:g}"
    if high is not None:
        operator = "<=" if group["high_inclusive"] else "<"
        return f"{operator}{high:g}"
    if low is not None:
        operator = ">=" if group["low_inclusive"] else ">"
        return f"{operator}{low:g}"
    return lab_config.ASSESSMENT_NOTES["unspecified_range"]

def _reference_group_name(group: dict) -> str:
    parts = group["group"].split(" / ", maxsplit=1)
    return parts[-1]

def _assessment_details(
    matched: list[dict], outside: list[dict], excluded: list[dict]
) -> str | None:
    clauses: list[str] = []
    if matched:
        names = [
            f"{_reference_group_name(group)} ({_display_reference_group(group)})"
            for group in matched
        ]
        clauses.append(f"Inside {' and '.join(names)}")
    if outside:
        names = [
            f"{_reference_group_name(group)} ({_display_reference_group(group)})"
            for group in outside
        ]
        clauses.append(f"outside {' and '.join(names)}")
    if excluded:
        age_excluded = [
            group for group in excluded
            if group["condition"] in {lab_config.REFERENCE_CONDITIONS[1], lab_config.REFERENCE_CONDITIONS[0], lab_config.REFERENCE_CONDITIONS[2]}
        ]
        oral_excluded = [
            group for group in excluded
            if group["condition"] == lab_config.REFERENCE_CONDITIONS[3]
        ]
        if age_excluded:
            names = " and ".join(_reference_group_name(group) for group in age_excluded)
            clauses.append(f"{names} excluded by age")
        if oral_excluded:
            clauses.append(
                lab_config.ASSESSMENT_NOTES["condition_excluded"]
            )
    return "; ".join(clauses) or None

def _classify_numeric_span(
    span: tuple[float | None, float | None], groups: list[dict]
) -> tuple[str, list[dict], list[dict]]:
    value_low, value_high = span
    matched: list[dict] = []
    outside: list[dict] = []
    for group in groups:
        ref_low, ref_high = group["low"], group["high"]
        below = ref_low is not None and (
            value_low is None
            or value_low < ref_low
            or (value_low == ref_low and not group["low_inclusive"])
        )
        above = ref_high is not None and (
            value_high is None
            or value_high > ref_high
            or (value_high == ref_high and not group["high_inclusive"])
        )
        if above:
            outside.append({**group, "status": lab_config.RESULT_FLAGS["high"]})
        elif below:
            outside.append({**group, "status": lab_config.RESULT_FLAGS["low"]})
        else:
            matched.append(group)
    if len(matched) == len(groups):
        return lab_config.RESULT_FLAGS["normal"], matched, outside
    if not matched and outside and all(item["status"] == lab_config.RESULT_FLAGS["high"] for item in outside):
        return lab_config.RESULT_FLAGS["high"], matched, outside
    if not matched and outside and all(item["status"] == lab_config.RESULT_FLAGS["low"] for item in outside):
        return lab_config.RESULT_FLAGS["low"], matched, outside
    return lab_config.RESULT_FLAGS["needs_context"], matched, outside

def _categorical_flag(value: str, reference: str) -> tuple[str, str | None]:
    normalize = lambda text: re.sub(r"[^a-z0-9]", "", text.casefold())
    actual, expected = normalize(value), normalize(reference)
    if actual == expected:
        return lab_config.RESULT_FLAGS["normal"], None
    if SequenceMatcher(None, actual, expected).ratio() >= (
        lab_config.CATEGORICAL_MATCH_THRESHOLD
    ):
        return (
            lab_config.RESULT_FLAGS["normal"],
            lab_config.ASSESSMENT_NOTES["spelling_variant"],
        )
    return (
        lab_config.RESULT_FLAGS["abnormal"],
        lab_config.ASSESSMENT_NOTES["differs_from_reference"],
    )

def _is_unreadable_range(value: str | None) -> bool:
    normalized = _normalize_key(value or "")
    return any(_normalize_key(marker) in normalized for marker in lab_config.UNREADABLE_RANGE_MARKERS)

def _process_results(
    results: list[LabResultInput],
    patient_age: int | None,
    patient_sex: str | None,
) -> list[dict]:
    processed: list[dict] = []
    for submitted_item in results:
        printed_name = submitted_item.printed_name or submitted_item.test_name
        printed_unit = (
            submitted_item.printed_unit
            if submitted_item.printed_unit is not None
            else submitted_item.unit
        )
        normalized_name, normalized_method = _normalize_result_method(
            printed_name, submitted_item.method
        )
        normalized_unit = _normalize_report_unit(printed_unit, normalized_name)
        unit_unclear = submitted_item.unit_unclear or (
            normalized_unit is not None
            and not _is_known_report_unit(normalized_unit)
        )
        item = submitted_item.model_copy(
            update={
                "test_name": normalized_name,
                "unit": None if unit_unclear else normalized_unit,
                "printed_name": printed_name,
                "printed_unit": printed_unit,
                "unit_unclear": unit_unclear,
                "unit_note": (
                    f"The unit for {normalized_name} needs manual review."
                    if unit_unclear
                    else None
                ),
                "method": normalized_method,
            }
        )
        band_groups = _parse_banded_reference_groups(item.reference_range)
        if band_groups is not None:
            all_groups = band_groups
        elif item.reference_range:
            all_groups = _parse_reference_groups(item.reference_range) or []
        elif item.reference_low is not None or item.reference_high is not None:
            all_groups = [{
                "group": lab_config.REFERENCE_GROUP_DISPLAY_LABELS["printed_range"],
                "sex": None,
                "low": item.reference_low,
                "high": item.reference_high,
                "high_inclusive": True,
                "low_inclusive": True,
                "age_min": None,
                "age_max": None,
                "condition": None,
            }]
        else:
            all_groups = []

        if band_groups is not None:
            applicable_groups, excluded_groups, missing_context = (
                band_groups,
                [],
                None,
            )
        else:
            applicable_groups, excluded_groups, missing_context = (
                _applicable_reference_groups(
                    all_groups, patient_age, patient_sex
                )
                if all_groups
                else ([], [], None)
            )
        reference_low = None
        reference_high = None
        low_inclusive = True
        high_inclusive = True
        if len(applicable_groups) == 1:
            selected = applicable_groups[0]
            reference_low = selected["low"]
            reference_high = selected["high"]
            low_inclusive = selected["low_inclusive"]
            high_inclusive = selected["high_inclusive"]

        matched_groups: list[dict] = []
        outside_groups: list[dict] = []
        assessment_note: str | None = None
        band_label: str | None = None
        value = _numeric_value(item.value)
        value_span = _numeric_span(item.value)
        qualitative_range = _qualitative_reference(item.reference_range)
        qualitative_value = (
            _match_qualitative_term(str(item.value))
            if not isinstance(item.value, (int, float))
            else (None, False)
        )
        if band_groups is not None and value is not None:
            scale_type = "banded"
            flag, band_label, assessment_note = _classify_banded_value(
                value, band_groups
            )
        elif qualitative_range is not None:
            scale_type = "qualitative"
            actual_term = qualitative_value[0]
            lower_term, upper_term = qualitative_range
            actual_scale = _qualitative_scale(actual_term) if actual_term else None
            lower_scale = _qualitative_scale(lower_term)
            upper_scale = _qualitative_scale(upper_term)
            if (
                actual_scale is None
                or lower_scale is None
                or upper_scale is None
                or actual_scale[0] != lower_scale[0]
                or lower_scale[0] != upper_scale[0]
            ):
                flag = lab_config.RESULT_FLAGS["not_assessed"]
                assessment_note = lab_config.ASSESSMENT_NOTES[
                    "unknown_qualitative_term"
                ]
            elif actual_scale[1] < lower_scale[1]:
                flag = (
                    lab_config.RESULT_FLAGS["low"]
                    if lab_config.QUALITATIVE_SCALE_DIRECTIONS[actual_scale[0]]
                    == "ordered"
                    else lab_config.RESULT_FLAGS["abnormal"]
                )
            elif actual_scale[1] > upper_scale[1]:
                flag = (
                    lab_config.RESULT_FLAGS["high"]
                    if lab_config.QUALITATIVE_SCALE_DIRECTIONS[actual_scale[0]]
                    == "ordered"
                    else lab_config.RESULT_FLAGS["abnormal"]
                )
            else:
                flag = lab_config.RESULT_FLAGS["normal"]
        elif value_span is not None and value is None:
            scale_type = "numeric_range"
            if missing_context:
                flag = lab_config.RESULT_FLAGS["not_assessed"]
                assessment_note = missing_context
            elif applicable_groups:
                flag, matched_groups, outside_groups = _classify_numeric_span(
                    value_span, applicable_groups
                )
                assessment_note = _assessment_details(
                    matched_groups, outside_groups, excluded_groups
                )
            else:
                flag = lab_config.RESULT_FLAGS["not_assessed"]
                assessment_note = lab_config.ASSESSMENT_NOTES[
                    "no_reference_range"
                    if not item.reference_range
                    else "unreadable_range"
                ]
        elif missing_context:
            scale_type = "numeric" if value is not None else "categorical"
            flag = lab_config.RESULT_FLAGS["not_assessed"]
            assessment_note = missing_context
        elif all_groups and not applicable_groups:
            scale_type = "numeric" if value is not None else "categorical"
            flag = lab_config.RESULT_FLAGS["not_assessed"]
            if any(
                group["condition"] == lab_config.REFERENCE_CONDITIONS[3]
                for group in excluded_groups
            ):
                assessment_note = lab_config.ASSESSMENT_NOTES[
                    "condition_status_missing"
                ]
            elif any(
                group["condition"] in {lab_config.REFERENCE_CONDITIONS[1], lab_config.REFERENCE_CONDITIONS[0], lab_config.REFERENCE_CONDITIONS[2]}
                for group in excluded_groups
            ):
                assessment_note = lab_config.ASSESSMENT_NOTES["patient_age_group"]
            else:
                assessment_note = lab_config.ASSESSMENT_NOTES["patient_sex_group"]
        elif applicable_groups and value is not None:
            scale_type = "numeric"
            flag, matched_groups, outside_groups = _classify_against_groups(
                value, applicable_groups
            )
            assessment_note = _assessment_details(
                matched_groups, outside_groups, excluded_groups
            )
            conditions = {group["condition"] for group in applicable_groups}
            if flag == lab_config.RESULT_FLAGS["needs_context"]:
                reason = (
                    lab_config.ASSESSMENT_CONTEXT_LABELS["cycle_phase"]
                    + " / "
                    + lab_config.ASSESSMENT_CONTEXT_LABELS["pregnancy_status"]
                    if conditions.intersection({
                        lab_config.REFERENCE_CONDITIONS[4],
                        lab_config.REFERENCE_CONDITIONS[5],
                        lab_config.REFERENCE_CONDITIONS[6],
                        lab_config.REFERENCE_CONDITIONS[7],
                        lab_config.REFERENCE_CONDITIONS[8],
                        lab_config.REFERENCE_CONDITIONS[9],
                    })
                    else lab_config.ASSESSMENT_CONTEXT_LABELS["reference_group"]
                )
                assessment_note = (
                    f"{assessment_note}; needs {reason}"
                    if assessment_note
                    else f"needs {reason}"
                )
        elif value is None and isinstance(item.value, str) and item.value.strip():
            if qualitative_value[0] is not None:
                scale_type = "qualitative"
                flag = lab_config.RESULT_FLAGS["not_assessed"]
                assessment_note = (
                    lab_config.ASSESSMENT_NOTES["no_reference_range"]
                    if not item.reference_range
                    else lab_config.ASSESSMENT_NOTES["unknown_qualitative_term"]
                )
            elif item.reference_range and not _parse_reference_range(item.reference_range):
                scale_type = "categorical"
                if _is_unreadable_range(item.reference_range):
                    flag = lab_config.RESULT_FLAGS["not_assessed"]
                    assessment_note = lab_config.ASSESSMENT_NOTES[
                        "unreadable_range"
                    ]
                elif _has_configured_range_separator(item.reference_range):
                    flag = lab_config.RESULT_FLAGS["not_assessed"]
                    assessment_note = lab_config.ASSESSMENT_NOTES[
                        "unknown_qualitative_term"
                    ]
                else:
                    flag, assessment_note = _categorical_flag(
                        item.value, item.reference_range
                    )
            else:
                scale_type = "categorical"
                flag = lab_config.RESULT_FLAGS["not_assessed"]
                assessment_note = (
                    lab_config.ASSESSMENT_NOTES["unreadable_range"]
                    if item.reference_range
                    else lab_config.ASSESSMENT_NOTES["no_reference_range"]
                )
        elif not all_groups:
            scale_type = "numeric" if value is not None else "categorical"
            flag = flag_result(item)
            assessment_note = (
                lab_config.ASSESSMENT_NOTES["no_reference_range"]
                if not item.reference_range
                else lab_config.ASSESSMENT_NOTES["unreadable_range"]
            )
        else:
            scale_type = "numeric" if value is not None else "categorical"
            flag = flag_result(
                item,
                reference_low,
                reference_high,
                low_inclusive=low_inclusive,
                high_inclusive=high_inclusive,
            )
            assessment_note = _assessment_details(
                [], [], excluded_groups
            )
        critical = False
        reference_range_text = (
            _normalize_report_range(item.reference_range)
            if item.reference_range
            else _reference_text(item.reference_low, item.reference_high)
        )
        result_data = item.model_dump(exclude={"source_flag"})
        result_data.update(
            {
                "reference_range": reference_range_text,
                "reference_groups": all_groups,
                "scale_type": scale_type,
                "band": band_label,
                "reference_low": reference_low,
                "reference_high": reference_high,
                "assessment_note": assessment_note,
                "flag": flag,
                "critical": critical,
                "critical_reason": None,
                "plausibility_unclear": False,
            }
        )
        processed.append(result_data)
    _apply_consistency_rules(processed)
    return processed

def _apply_consistency_rules(results: list[dict]) -> None:
    by_test = {_analyte_key(item["test_name"]): item for item in results}
    for rule in lab_config.CONSISTENCY_RULES:
        target = by_test.get(_analyte_key(rule["target"]))
        if target is None:
            continue
        numerator = by_test.get(_analyte_key(rule["numerator"]))
        denominator = by_test.get(_analyte_key(rule["denominator"]))
        if numerator is None or denominator is None:
            target["flag"] = lab_config.RESULT_FLAGS["needs_context"]
            target["assessment_note"] = lab_config.ASSESSMENT_NOTES[
                "consistency_inputs_missing"
            ]
            continue
        numerator_value = _numeric_value(numerator["value"])
        denominator_value = _numeric_value(denominator["value"])
        target_value = _numeric_value(target["value"])
        if (
            numerator_value is None
            or denominator_value is None
            or target_value is None
            or denominator_value == 0
        ):
            target["flag"] = lab_config.RESULT_FLAGS["needs_context"]
            target["assessment_note"] = lab_config.ASSESSMENT_NOTES[
                "consistency_inputs_missing"
            ]
            continue
        operations = {"divide": lambda: numerator_value / denominator_value}
        operation = operations.get(rule["operation"])
        if operation is None:
            raise ValueError(f"Unsupported consistency operation: {rule['operation']}")
        expected = operation()
        if abs(target_value - expected) > rule["tolerance"]:
            target["flag"] = lab_config.RESULT_FLAGS["needs_context"]
            target["assessment_note"] = lab_config.ASSESSMENT_NOTES[
                "consistency_value_mismatch"
            ]
