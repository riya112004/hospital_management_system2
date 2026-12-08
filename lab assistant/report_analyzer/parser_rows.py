import re
import lab_config
from .models import StructuredLabResult
from .ranges import (
    _ALL_RANGE_OPERATORS,
    _normalize_key,
    _numeric_value,
    _parse_reference_range,
    _qualitative_reference,
    _RANGE_NUMBER,
)
from .parser_normalization import _is_known_report_unit, _is_missing_report_value
_NUMBER_PATTERN = re.compile(
    r"(?<![\w.^])[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)(?![\w^])"
)

_RANGE_PATTERN = re.compile(
    rf"(?:{_ALL_RANGE_OPERATORS})\s*{_RANGE_NUMBER}"
    rf"|{_RANGE_NUMBER}\s*(?:-|–|—|to)\s*{_RANGE_NUMBER}",
    re.IGNORECASE,
)

def _report_cell_range(value: str) -> str | None:
    stripped = value.strip().strip("()[]{} ")
    if _parse_reference_range(stripped) or _qualitative_reference(stripped):
        return stripped
    return None

def _parse_table_result_row(
    cells: list[str], *, unit_column_present: bool = False
) -> StructuredLabResult | None:
    cells = [cell.strip() for cell in cells if cell.strip()]
    if len(cells) < 2:
        return None
    test_name = cells[0].strip(" :|-")
    if not test_name or _normalize_key(test_name) in {
        _normalize_key(label) for label in lab_config.REPORT_HEADER_LABELS
    }:
        return None

    value = cells[1].strip()
    if _is_missing_report_value(value):
        return None

    reference_range = None
    unit_parts: list[str] = []
    range_index: int | None = None
    range_prefix = ""
    for index in range(len(cells) - 1, 1, -1):
        candidate = _report_cell_range(cells[index])
        if candidate is not None:
            reference_range = candidate
            range_index = index
            break
        range_matches = list(_RANGE_PATTERN.finditer(cells[index]))
        if len(range_matches) == 1:
            range_match = range_matches[0]
            reference_range = range_match.group(0).strip()
            range_index = index
            range_prefix = cells[index][:range_match.start()].strip()
            break
    if range_index is None and len(cells) >= 4:
        reference_range = cells[-1]
        range_index = len(cells) - 1
    elif (
        range_index is None
        and len(cells) == 3
        and _numeric_value(value) is None
        and not _is_known_report_unit(cells[-1])
    ):
        reference_range = cells[-1]
        range_index = len(cells) - 1
    if range_index is not None:
        unit_parts = cells[2:range_index]
        if range_prefix:
            unit_parts.append(range_prefix)
    else:
        unit_parts = cells[2:]

    inline_range = _RANGE_PATTERN.search(value)
    if inline_range:
        reference_range = inline_range.group(0).strip()
        value = value[:inline_range.start()].strip()
    value_number = _NUMBER_PATTERN.search(value)
    if value_number and not value.strip():
        return None
    if value_number and value_number.start() > 0 and not unit_parts:
        unit_parts.append(value[value_number.end():].strip())
        value = value[value_number.start():value_number.end()]

    unit = " ".join(
        part for part in unit_parts if part and not _is_status_marker(part)
    ).strip()
    unit = re.sub(r"\s+", "", unit)
    if not value:
        return None
    return StructuredLabResult(
        test_name=test_name,
        value=value,
        unit=unit or None,
        reference_range=reference_range,
        flag="PENDING_RANGE",
        unit_unclear=unit_column_present and not unit,
    )

def _is_status_marker(value: str) -> bool:
    normalized = _normalize_key(value)
    return bool(normalized) and normalized in {
        _normalize_key(marker) for marker in lab_config.CBC_STATUS_MARKERS
    }
