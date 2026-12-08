import re
from difflib import SequenceMatcher
from itertools import product
import lab_config
from .models import LabResultInput
from .range_numeric import _RANGE_SEPARATOR, _normalize_key, _numeric_value
def flag_result(
    result: LabResultInput,
    reference_low: float | None = None,
    reference_high: float | None = None,
    *,
    low_inclusive: bool = True,
    high_inclusive: bool = True,
) -> str:
    value = _numeric_value(result.value)
    if value is None:
        expected = _qualitative_reference(result.reference_range)
        actual, _ = (
            _match_qualitative_term(result.value)
            if isinstance(result.value, str)
            else (None, False)
        )
        if expected is not None and actual is not None:
            actual_scale = _qualitative_scale(actual)
            lower_scale = _qualitative_scale(expected[0])
            upper_scale = _qualitative_scale(expected[1])
            if (
                actual_scale is None
                or lower_scale is None
                or upper_scale is None
                or actual_scale[0] != lower_scale[0]
                or lower_scale[0] != upper_scale[0]
            ):
                return lab_config.RESULT_FLAGS["not_assessed"]
            if actual_scale[1] < lower_scale[1]:
                return (
                    lab_config.RESULT_FLAGS["low"]
                    if lab_config.QUALITATIVE_SCALE_DIRECTIONS[actual_scale[0]]
                    == "ordered"
                    else lab_config.RESULT_FLAGS["abnormal"]
                )
            if actual_scale[1] > upper_scale[1]:
                return (
                    lab_config.RESULT_FLAGS["high"]
                    if lab_config.QUALITATIVE_SCALE_DIRECTIONS[actual_scale[0]]
                    == "ordered"
                    else lab_config.RESULT_FLAGS["abnormal"]
                )
            return lab_config.RESULT_FLAGS["normal"]
        return (
            lab_config.RESULT_FLAGS["pending_review"]
            if result.source_flag == lab_config.SOURCE_FLAGS[1]
            else lab_config.RESULT_FLAGS["not_assessed"]
        )
    if reference_low is None and reference_high is None:
        return lab_config.RESULT_FLAGS["not_assessed"]
    if reference_low is not None and (
        value < reference_low or (value == reference_low and not low_inclusive)
    ):
        return lab_config.RESULT_FLAGS["low"]
    if reference_high is not None and (
        value > reference_high or (value == reference_high and not high_inclusive)
    ):
        return lab_config.RESULT_FLAGS["high"]
    return lab_config.RESULT_FLAGS["normal"]

def _qualitative_scale(term: str) -> tuple[int, int, str] | None:
    normalized = _normalize_key(term)
    for scale_index, scale in enumerate(lab_config.QUALITATIVE_SCALES):
        for term_index, configured_term in enumerate(scale):
            if normalized == _normalize_key(configured_term):
                return scale_index, term_index, configured_term
    return None

def _ocr_candidates(value: str) -> list[str]:
    original = value.casefold()
    options: list[tuple[str, ...]] = []
    for character in original:
        alternatives = lab_config.OCR_CONFUSABLES.get(character)
        options.append(
            tuple(dict.fromkeys((character, *(alternatives or ()))))
        )

    candidates: list[str] = []
    for index, parts in enumerate(product(*options)):
        if index >= 512:
            break
        candidates.append("".join(parts))
    if lab_config.OCR_REVERSE_TOKEN_CANDIDATES:
        candidates.extend(candidate[::-1] for candidate in tuple(candidates))
    return candidates

def _match_qualitative_term(value: str) -> tuple[str | None, bool]:
    normalized = _normalize_key(value)
    alias = lab_config.QUALITATIVE_VALUE_ALIASES.get(normalized)
    if alias:
        return alias, _normalize_key(alias) != normalized
    exact = _qualitative_scale(normalized)
    if exact:
        return exact[2], False

    vocabulary = [
        term
        for scale in lab_config.QUALITATIVE_SCALES
        for term in scale
    ]
    for candidate in _ocr_candidates(value):
        cleaned = _normalize_key(candidate)
        for term in vocabulary:
            if SequenceMatcher(None, cleaned, _normalize_key(term)).ratio() >= (
                lab_config.QUALITATIVE_MATCH_THRESHOLD
            ):
                return term, _normalize_key(value) != _normalize_key(term)
    return None, False

def _qualitative_reference(value: str | None) -> tuple[str, str] | None:
    if not value:
        return None
    cleaned = value.strip().strip("()[]{} ")
    terms = re.split(
        rf"\s*(?:{_RANGE_SEPARATOR})\s*", cleaned, maxsplit=1, flags=re.I
    )
    if len(terms) not in (1, 2):
        return None
    matched = [_match_qualitative_term(term.strip()) for term in terms]
    if any(term is None for term, _ in matched):
        return None
    first, second = matched[0][0], matched[-1][0]
    first_scale, second_scale = _qualitative_scale(first), _qualitative_scale(second)
    if (
        first_scale is None
        or second_scale is None
        or first_scale[0] != second_scale[0]
    ):
        return None
    return first, second

def _has_configured_range_separator(value: str | None) -> bool:
    return bool(value and re.search(rf"\s*(?:{_RANGE_SEPARATOR})\s*", value, re.I))
