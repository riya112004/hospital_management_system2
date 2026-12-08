import re
import lab_config
from .range_numeric import _ALL_RANGE_OPERATORS, _RANGE_NUMBER, _RANGE_SEPARATOR, _normalize_key, _parse_reference_range
_GROUP_RANGE_PATTERN = re.compile(
    rf"(?:{_ALL_RANGE_OPERATORS})\s*{_RANGE_NUMBER}"
    rf"|{_RANGE_NUMBER}\s*(?:{_RANGE_SEPARATOR})\s*{_RANGE_NUMBER}",
    re.IGNORECASE,
)

_REFERENCE_GROUP_LABEL_PATTERN = "|".join(
    f"(?:{pattern})"
    for pattern, _ in lab_config.REFERENCE_GROUP_LABEL_PATTERNS
)

_REFERENCE_GROUP_LABEL = re.compile(
    rf"\b({_REFERENCE_GROUP_LABEL_PATTERN})\b",
    re.IGNORECASE,
)

def _canonical_group_label(
    value: str,
) -> tuple[str | None, str | None, str | None]:
    key = _normalize_key(value)
    category = lab_config.REFERENCE_GROUP_ALIASES.get(key)
    return category if category is not None else (None, None, None)

def _parse_reference_groups(value: str | None) -> list[dict] | None:
    if not value:
        return None
    text = value.strip()
    for noise_prefix in lab_config.RANGE_NOISE_PREFIXES:
        text = re.sub(
            rf"^\s*\(?{re.escape(noise_prefix)}\s*",
            "",
            text,
            flags=re.IGNORECASE,
        )
    matches = list(_GROUP_RANGE_PATTERN.finditer(text))
    if not matches:
        return None

    groups: list[dict] = []
    current_sex: str | None = None
    current_condition: str | None = None
    current_label: str | None = None
    previous_end = 0
    for match in matches:
        segment = text[previous_end:match.start()]
        labels = list(_REFERENCE_GROUP_LABEL.finditer(segment))
        for label in labels:
            sex_label, condition, group_label = _canonical_group_label(label.group(1))
            if sex_label is None and condition is None and group_label is None:
                return None
            if sex_label is not None:
                current_sex = sex_label
                current_condition = None
                current_label = None
            elif condition is not None:
                current_condition = condition
                current_label = group_label
                if condition in lab_config.FEMALE_REFERENCE_CONDITIONS and current_sex is None:
                    current_sex = lab_config.PATIENT_SEX_VALUES[0]

        parsed = _parse_reference_range(match.group(0))
        if parsed is None:
            previous_end = match.end()
            continue
        if current_condition == lab_config.REFERENCE_CONDITIONS[0]:
            age_min, age_max = None, lab_config.PREPUBERTAL_AGE_MAX
        elif current_condition in {lab_config.REFERENCE_CONDITIONS[1], lab_config.REFERENCE_CONDITIONS[2]}:
            age_min, age_max = lab_config.POSTMENOPAUSAL_AGE_MIN, None
        else:
            age_min, age_max = None, None
        group_parts = [
            part for part in (
                lab_config.REFERENCE_SEX_LABELS[lab_config.PATIENT_SEX_VALUES[0]] if current_sex == lab_config.PATIENT_SEX_VALUES[0]
                else lab_config.REFERENCE_SEX_LABELS[lab_config.PATIENT_SEX_VALUES[1]] if current_sex == lab_config.PATIENT_SEX_VALUES[1]
                else None,
                current_label,
            ) if part
        ]
        groups.append({
            "group": " / ".join(group_parts)
            or lab_config.REFERENCE_GROUP_DISPLAY_LABELS["printed_range"],
            "sex": current_sex,
            "low": parsed.low,
            "high": parsed.high,
            "high_inclusive": parsed.high_inclusive,
            "low_inclusive": parsed.low_inclusive,
            "age_min": age_min,
            "age_max": age_max,
            "condition": current_condition,
        })
        previous_end = match.end()

    deduplicated: list[dict] = []
    seen: set[tuple] = set()
    for group in groups:
        identity = tuple(group.items())
        if identity not in seen:
            deduplicated.append(group)
            seen.add(identity)
    if len(deduplicated) > 1 and not any(
        group["sex"] or group["condition"] for group in deduplicated
    ):
        return None
    return deduplicated or None

def _normalize_band_label(value: str) -> str:
    label = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", value.strip())
    label = re.sub(r"\s+", " ", label)
    return lab_config.BAND_LABEL_ALIASES.get(_normalize_key(label), "")

def _parse_banded_reference_groups(value: str | None) -> list[dict] | None:
    if not value:
        return None

    bands: list[dict] = []
    seen: set[tuple] = set()
    for line in value.splitlines():
        match = re.fullmatch(r"\s*([^:]{1,60}?)\s*:\s*(.*?)\s*", line)
        if match is None:
            continue
        parsed = _parse_reference_range(match.group(2))
        if parsed is None:
            continue
        if _normalize_key(match.group(1)) in {
            _normalize_key(label) for label in lab_config.REMARK_STOP_LABELS
        }:
            continue
        label = _normalize_band_label(match.group(1))
        if not label:
            return None
        band = {
            "label": label,
            "low": parsed.low,
            "high": parsed.high,
            "low_inclusive": parsed.low_inclusive,
            "high_inclusive": parsed.high_inclusive,
        }
        identity = tuple(band.items())
        if identity not in seen:
            bands.append(band)
            seen.add(identity)
    return bands if len(bands) >= 3 else None

def _band_contains(value: float, band: dict) -> bool:
    low, high = band["low"], band["high"]
    above_low = low is None or value > low or (
        value == low and band["low_inclusive"]
    )
    below_high = high is None or value < high or (
        value == high and band["high_inclusive"]
    )
    return above_low and below_high

def _classify_banded_value(
    value: float, bands: list[dict]
) -> tuple[str, str | None, str | None]:
    selected_index: int | None = None
    on_boundary = False

    for index, (lower_band, upper_band) in enumerate(zip(bands, bands[1:])):
        boundary = lower_band["high"]
        if boundary is not None and boundary == upper_band["low"] and value == boundary:
            selected_index = index
            on_boundary = True
            break

    if selected_index is None:
        matching = [
            index for index, band in enumerate(bands) if _band_contains(value, band)
        ]
        if len(matching) != 1:
            return (
                lab_config.RESULT_FLAGS["needs_context"],
                None,
                lab_config.ASSESSMENT_NOTES["value_outside_bands"],
            )
        selected_index = matching[0]

    label = bands[selected_index]["label"]
    flag = lab_config.BAND_FLAGS.get(_normalize_key(label))
    if flag is None:
        return (
            lab_config.RESULT_FLAGS["not_assessed"],
            label,
            lab_config.ASSESSMENT_NOTES["unknown_band"],
        )
    return (
        flag,
        label,
        lab_config.ASSESSMENT_NOTES["on_boundary"] if on_boundary else None,
    )

def _applicable_reference_groups(
    groups: list[dict], patient_age: int | None, patient_sex: str | None
) -> tuple[list[dict], list[dict], str | None]:
    if any(group["sex"] for group in groups) and patient_sex not in (lab_config.PATIENT_SEX_VALUES[0], lab_config.PATIENT_SEX_VALUES[1]):
        return [], [], "needs patient sex"
    if any(
        group["condition"] in {lab_config.REFERENCE_CONDITIONS[1], lab_config.REFERENCE_CONDITIONS[0], lab_config.REFERENCE_CONDITIONS[2]}
        for group in groups
    ) and patient_age is None:
        return [], [], "needs patient age"
    if any(
        group.get("age_min") is not None or group.get("age_max") is not None
        for group in groups
    ) and patient_age is None:
        return [], [], "needs patient age"

    applicable: list[dict] = []
    excluded: list[dict] = []
    for group in groups:
        condition = group["condition"]
        if group["sex"] is not None and group["sex"] != patient_sex:
            excluded.append(group)
        elif (
            group.get("age_min") is not None
            and patient_age is not None
            and patient_age < group["age_min"]
        ):
            excluded.append(group)
        elif (
            group.get("age_max") is not None
            and patient_age is not None
            and patient_age > group["age_max"]
        ):
            excluded.append(group)
        elif (
            condition in {lab_config.REFERENCE_CONDITIONS[1], lab_config.REFERENCE_CONDITIONS[2]}
            and patient_age is not None
            and patient_age < lab_config.POSTMENOPAUSAL_AGE_MIN
        ):
            excluded.append(group)
        elif (
            condition == lab_config.REFERENCE_CONDITIONS[0]
            and patient_age is not None
            and patient_age > lab_config.PREPUBERTAL_AGE_MAX
        ):
            excluded.append(group)
        elif condition == lab_config.REFERENCE_CONDITIONS[3]:
            excluded.append(group)
        else:
            applicable.append(group)
    return applicable, excluded, None

def _classify_against_groups(value: float, groups: list[dict]) -> tuple[str, list[dict], list[dict]]:
    matched: list[dict] = []
    outside: list[dict] = []
    for group in groups:
        low = group["low"]
        high = group["high"]
        below = low is not None and (
            value < low or (value == low and not group["low_inclusive"])
        )
        above = high is not None and (
            value > high or (value == high and not group["high_inclusive"])
        )
        if below or above:
            outside.append({**group, "status": lab_config.RESULT_FLAGS["low"] if below else lab_config.RESULT_FLAGS["high"]})
        else:
            matched.append(group)
    if len(matched) == len(groups):
        return lab_config.RESULT_FLAGS["normal"], matched, outside
    if not matched and outside and all(item["status"] == lab_config.RESULT_FLAGS["high"] for item in outside):
        return lab_config.RESULT_FLAGS["high"], matched, outside
    if not matched and outside and all(item["status"] == lab_config.RESULT_FLAGS["low"] for item in outside):
        return lab_config.RESULT_FLAGS["low"], matched, outside
    return lab_config.RESULT_FLAGS["needs_context"], matched, outside
