import re
import lab_config
from .ranges import (
    _normalize_key,
)
def _phrase_regex(value: str) -> str:
    return r"[\W_]*".join(re.escape(part) for part in value.split())

_REMARKS_STOP_LINE = re.compile(
    r"^\s*(?:" + "|".join(
        _phrase_regex(label) for label in lab_config.REMARK_STOP_LABELS
    ) + r")\b",
    re.IGNORECASE,
)

_REMARKS_CONTACT_LINE = re.compile(
    "|".join(lab_config.REMARK_CONTACT_PATTERNS), re.IGNORECASE
)

def _report_cells(line: str) -> list[str]:
    if "\t" in line:
        return [cell.strip() for cell in line.split("\t")]
    return [
        cell.strip()
        for cell in re.split(r"\s{2,}", line)
    ]

def _contains_configured_label(value: str, labels: tuple[str, ...]) -> bool:
    normalized_value = _normalize_key(value)
    return any(
        _normalize_key(label) in normalized_value
        for label in labels
    )

def _is_report_header_line(line: str) -> bool:
    if re.search(r"\d", line):
        return False
    header_keys = {
        _normalize_key(label) for label in lab_config.REPORT_HEADER_LABELS
    }
    cells = [cell for cell in _report_cells(line) if cell]
    matches = sum(_normalize_key(cell) in header_keys for cell in cells)
    return bool(cells) and (
        matches == len(cells)
        or matches >= 2
    )

def _absolute_count_value_start(lines: list[str], line_index: int) -> int:
    header_cells = _report_cells(lines[line_index])
    label_indexes = [
        index
        for index, cell in enumerate(header_cells)
        if _contains_configured_label(
            cell, lab_config.ABSOLUTE_COUNT_HEADER_LABELS
        )
    ]
    label_index = (
        label_indexes[0]
        if label_indexes and len(header_cells) > 1
        else None
    )
    result_positions: list[tuple[int, int]] = []
    window_end = min(
        line_index + lab_config.ABSOLUTE_COUNT_HEADER_LOOKAHEAD + 1,
        len(lines),
    )
    for row_index in range(line_index, window_end):
        for cell_index, cell in enumerate(_report_cells(lines[row_index])):
            if _contains_configured_label(
                cell, lab_config.ABSOLUTE_COUNT_RESULT_HEADER_LABELS
            ):
                result_positions.append((row_index, cell_index))

    if len(result_positions) >= 2:
        second_result_index = result_positions[1][1]
        if second_result_index >= 2 or label_index is None:
            return second_result_index
    if label_index is not None:
        return label_index
    return lab_config.ABSOLUTE_COUNT_DEFAULT_VALUE_START

def _absolute_count_header_layout(
    lines: list[str],
) -> tuple[dict[int, int], set[int]]:
    starts: dict[int, int] = {}
    header_lines: set[int] = set()
    for line_index, line in enumerate(lines):
        if not _contains_configured_label(
            line, lab_config.ABSOLUTE_COUNT_HEADER_LABELS
        ):
            continue
        starts[line_index] = _absolute_count_value_start(lines, line_index)
        header_lines.add(line_index)
        lookahead_end = min(
            line_index + lab_config.ABSOLUTE_COUNT_HEADER_LOOKAHEAD + 1,
            len(lines),
        )
        header_lines.update(
            index
            for index in range(line_index + 1, lookahead_end)
            if _is_report_header_line(lines[index])
        )
    return starts, header_lines

def _has_unit_header(lines: list[str]) -> bool:
    unit_keys = {
        _normalize_key(label) for label in lab_config.REPORT_UNIT_HEADER_LABELS
    }
    return any(
        _normalize_key(cell) in unit_keys
        for line in lines
        for cell in _report_cells(line)
    )
