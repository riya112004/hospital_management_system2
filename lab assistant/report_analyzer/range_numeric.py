import math
import re
import lab_config
from .models import ParsedReferenceRange
def _normalize_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())

def _numeric_value(value: str | float) -> float | None:
    numeric = _parse_number(value)
    if numeric is None:
        return None
    return numeric if math.isfinite(numeric) else None

def _parse_number(value: str | int | float) -> float | None:
    if isinstance(value, (int, float)):
        numeric = float(value)
        return numeric if math.isfinite(numeric) else None
    if not isinstance(value, str):
        return None
    text = value.strip()
    grouping = lab_config.NUMBER_FORMAT["group_separator"]
    decimal = lab_config.NUMBER_FORMAT["decimal_separator"]
    group_size = lab_config.NUMBER_FORMAT["group_size"]
    if grouping and grouping in text:
        integer_part = text.lstrip("+-").split(decimal, 1)[0]
        groups = integer_part.split(grouping)
        if (
            len(groups) < 2
            or not groups[0].isdigit()
            or not 1 <= len(groups[0]) <= group_size
            or any(len(group) != group_size or not group.isdigit() for group in groups[1:])
        ):
            return None
        text = text.replace(grouping, "")
    if decimal != ".":
        if text.count(decimal) > 1:
            return None
        text = text.replace(decimal, ".")
    try:
        numeric = float(text)
    except ValueError:
        return None
    return numeric if math.isfinite(numeric) else None

def _reference_text(low: float | None, high: float | None) -> str | None:
    if low is not None and high is not None:
        return f"{low:g}-{high:g}"
    if low is not None:
        return f">={low:g}"
    if high is not None:
        return f"<={high:g}"
    return None

def _number_pattern() -> str:
    grouping = lab_config.NUMBER_FORMAT["group_separator"]
    decimal = lab_config.NUMBER_FORMAT["decimal_separator"]
    group_size = lab_config.NUMBER_FORMAT["group_size"]
    integer = (
        rf"(?:\d{{1,{group_size}}}(?:{re.escape(grouping)}\d{{{group_size}}})+|\d+)"
        if grouping
        else r"\d+"
    )
    decimal_part = re.escape(decimal)
    return rf"[+-]?(?:{integer}(?:{decimal_part}\d+)?|{decimal_part}\d+)"

_RANGE_NUMBER = _number_pattern()

def _range_separator_pattern() -> str:
    return "|".join(
        rf"\b{re.escape(separator)}\b"
        if separator.isalpha()
        else re.escape(separator)
        for separator in lab_config.RANGE_SEPARATORS
    )

_RANGE_SEPARATOR = _range_separator_pattern()

def _operator_pattern(values: tuple[str, ...]) -> str:
    return "|".join(
        r"\s*".join(re.escape(part) for part in value.split())
        for value in sorted(values, key=len, reverse=True)
    )

def _operator_is(operator: str, values: tuple[str, ...]) -> bool:
    normalized = re.sub(r"\s+", " ", operator.casefold()).strip()
    return normalized in {
        re.sub(r"\s+", " ", value.casefold()).strip() for value in values
    }

_UPPER_OPERATORS = _operator_pattern(
    lab_config.RANGE_OPERATORS["upper_inclusive"]
    + lab_config.RANGE_OPERATORS["upper_strict"]
)

_LOWER_OPERATORS = _operator_pattern(
    lab_config.RANGE_OPERATORS["lower_inclusive"]
    + lab_config.RANGE_OPERATORS["lower_strict"]
)

_ALL_RANGE_OPERATORS = _operator_pattern(
    tuple(
        operator
        for operators in lab_config.RANGE_OPERATORS.values()
        for operator in operators
    )
)

def _format_reference_number(value: float) -> str:
    return f"{value:g}"

def _parse_reference_range(
    value: str | None, patient_sex: str | None = None
) -> ParsedReferenceRange | None:
    if not value or not value.strip():
        return None

    text = value.strip().strip("()[]{} ")
    for noise_prefix in lab_config.RANGE_NOISE_PREFIXES:
        text = re.sub(
            rf"^{re.escape(noise_prefix)}\s*", "", text, flags=re.IGNORECASE
        ).strip()
    sex_terms = "|".join(
        re.escape(term)
        for term in sorted(lab_config.SEX_WORDS, key=len, reverse=True)
    )
    sex_specific = re.findall(
        rf"\b({sex_terms})\s*[:\-]?\s*"
        rf"({_ALL_RANGE_OPERATORS})"
        rf"\s*({_RANGE_NUMBER})",
        text,
        flags=re.IGNORECASE,
    )
    if sex_specific:
        if patient_sex not in (lab_config.PATIENT_SEX_VALUES[1], lab_config.PATIENT_SEX_VALUES[0]):
            return None
        target = lab_config.PATIENT_SEX_VALUES[1] if patient_sex == lab_config.PATIENT_SEX_VALUES[1] else lab_config.PATIENT_SEX_VALUES[0]
        selected = next(
            (
                entry
                for entry in sex_specific
                if lab_config.SEX_WORDS[entry[0].casefold()] == target
            ),
            None,
        )
        if selected is None:
            return None
        text = f"{selected[1]} {selected[2]}"

    range_match = re.fullmatch(
        rf"({_RANGE_NUMBER})\s*(?:{_RANGE_SEPARATOR})\s*({_RANGE_NUMBER})",
        text,
        re.IGNORECASE,
    )
    if range_match:
        low = _parse_number(range_match.group(1))
        high = _parse_number(range_match.group(2))
        if low is None or high is None:
            return None
        return ParsedReferenceRange(
            low,
            high,
            f"{_format_reference_number(low)}-{_format_reference_number(high)}",
        )

    upper_match = re.fullmatch(
        rf"({_UPPER_OPERATORS})"
        rf"\s*({_RANGE_NUMBER})",
        text,
        re.IGNORECASE,
    )
    if upper_match:
        operator, raw_bound = upper_match.groups()
        high = _parse_number(raw_bound)
        if high is None:
            return None
        inclusive = _operator_is(
            operator, lab_config.RANGE_OPERATORS["upper_inclusive"]
        )
        display_operator = "<=" if inclusive else "<"
        return ParsedReferenceRange(
            None,
            high,
            f"{display_operator}{_format_reference_number(high)}",
            high_inclusive=inclusive,
        )

    lower_match = re.fullmatch(
        rf"({_LOWER_OPERATORS})"
        rf"\s*({_RANGE_NUMBER})",
        text,
        re.IGNORECASE,
    )
    if lower_match:
        operator, raw_bound = lower_match.groups()
        low = _parse_number(raw_bound)
        if low is None:
            return None
        inclusive = _operator_is(
            operator, lab_config.RANGE_OPERATORS["lower_inclusive"]
        )
        display_operator = ">=" if inclusive else ">"
        return ParsedReferenceRange(
            low,
            None,
            f"{display_operator}{_format_reference_number(low)}",
            low_inclusive=inclusive,
        )

    return None

def _numeric_span(value: str | int | float | None) -> tuple[float | None, float | None] | None:
    if isinstance(value, (int, float)):
        return None
    if not isinstance(value, str):
        return None
    parsed = _parse_reference_range(value)
    if parsed is None:
        return None
    return parsed.low, parsed.high
