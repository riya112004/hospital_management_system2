import re
import lab_config
from .models import StructuredLabReport, StructuredLabResult, UnclearLabValue
from .ranges import (
    _normalize_key,
)
from .parser_helpers import _absolute_count_header_layout, _has_unit_header, _is_report_header_line, _report_cells
from .parser_metadata import _assign_structured_sections, _is_report_result_stop_line
from .parser_normalization import _clean_report_test_name, _normalize_structured_report
from .parser_rows import _NUMBER_PATTERN, _RANGE_PATTERN, _parse_table_result_row
_CBC_LABELS_BY_LENGTH = sorted(
    lab_config.CBC_LABEL_ALIASES.items(),
    key=lambda item: len(re.sub(r"[^a-z0-9]", "", item[0])),
    reverse=True,
)

def _normalized_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())

def _cbc_label(value: str) -> str | None:
    normalized = _normalized_text(value)
    for alias, canonical in _CBC_LABELS_BY_LENGTH:
        normalized_alias = _normalized_text(alias)
        remainder = normalized[len(normalized_alias):]
        if normalized.startswith(normalized_alias) and (
            not remainder or remainder[0].isdigit()
        ):
            return canonical
    return None

def _analyte_key(value: str) -> str:
    cleaned = _clean_report_test_name(value)
    normalized = _normalize_key(_cbc_label(cleaned) or cleaned)
    return lab_config.ANALYTE_KEY_ALIASES.get(normalized, normalized)

def _parse_cbc_row(
    cells: list[str], *, unit_column_present: bool = False
) -> StructuredLabResult | None:
    if not cells:
        return None
    raw_name = cells[0].strip(" :|-")
    canonical_name = _cbc_label(raw_name)
    if canonical_name is None:
        return None

    number_match: re.Match[str] | None = None
    value_cell_index = 0
    for index, cell in enumerate(cells):
        start = 0
        if index == 0:
            label_number = _NUMBER_PATTERN.search(cell)
            if label_number:
                start = label_number.start()
        match = _NUMBER_PATTERN.search(cell, start)
        if match:
            if _RANGE_PATTERN.match(cell[match.start():]):
                continue
            number_match = match
            value_cell_index = index
            break
    if number_match is None:
        return None

    value = number_match.group(0)
    tail = cells[value_cell_index][number_match.end():].strip()
    range_value: str | None = None
    range_match: re.Match[str] | None = None
    range_cell_index = len(cells)
    for index in range(value_cell_index, len(cells)):
        cell_range_match = _RANGE_PATTERN.search(cells[index])
        if cell_range_match:
            range_match = cell_range_match
            range_value = cell_range_match.group(0).strip()
            range_cell_index = index
            break
    if range_value is None:
        remainder = " ".join(cells[value_cell_index + 1:])
        range_match = _RANGE_PATTERN.search(remainder)
        if range_match:
            range_value = range_match.group(0).strip()

    unit_parts = [tail]
    if range_cell_index == value_cell_index and range_match is not None:
        unit_parts = [
            cells[value_cell_index][number_match.end():range_match.start()]
        ]
    unit_parts.extend(cells[value_cell_index + 1:range_cell_index])
    if range_match is not None and range_cell_index > value_cell_index:
        unit_parts.append(cells[range_cell_index][:range_match.start()])
    unit = " ".join(part.strip() for part in unit_parts if part.strip())
    if range_value:
        unit = unit.replace(range_value, "").strip()
    unit = re.sub(
        rf"(?:^|\s){lab_config.CBC_STATUS_MARKER_PATTERN}$",
        "",
        unit,
        flags=re.IGNORECASE,
    ).strip()
    unit = re.sub(r"\s+", "", unit)

    name_match = _NUMBER_PATTERN.search(raw_name)
    test_name = raw_name[:name_match.start()].strip(" :|-") if name_match else raw_name
    return StructuredLabResult(
        test_name=test_name or canonical_name,
        value=value,
        unit=unit or None,
        reference_range=range_value,
        flag="PENDING_RANGE",
        unit_unclear=unit_column_present and not unit,
    )

def parse_cbc_report(text: str) -> StructuredLabReport | None:
    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not _is_report_result_stop_line(line)
    ]
    explicit_cbc_heading = any(
        any(_normalize_key(heading) in _normalize_key(line) for heading in lab_config.CBC_HEADINGS)
        for line in lines
    )
    matched_labels = {
        _cbc_label(re.split(r"\t|\s{2,}", line, maxsplit=1)[0].strip(" :|-"))
        for line in lines
    } - {None}
    if not explicit_cbc_heading and len(matched_labels) < 2:
        return None

    results: list[StructuredLabResult] = []
    unclear_values: list[UnclearLabValue] = []
    metadata_terms = lab_config.REPORT_METADATA_MARKERS
    absolute_count_start: int | None = None
    absolute_starts, absolute_header_lines = _absolute_count_header_layout(lines)
    unit_column_present = _has_unit_header(lines)
    for line_index, line in enumerate(lines):
        if line_index in absolute_starts:
            absolute_count_start = absolute_starts[line_index]
        if line_index in absolute_header_lines or _is_report_header_line(line):
            continue
        line_key = _normalize_key(line)
        if (
            line.startswith("[Page ")
            or any(
                line_key.startswith(_normalize_key(term))
                for term in metadata_terms
            )
        ):
            continue
        cells = [cell for cell in _report_cells(line) if cell]
        if absolute_count_start is not None:
            differential_results = _parse_differential_table_row(
                cells,
                absolute_count_start,
                cbc=True,
                unit_column_present=unit_column_present,
            )
            if differential_results is not None:
                results.extend(differential_results)
                continue
        parsed = _parse_cbc_row(
            cells, unit_column_present=unit_column_present
        )
        if parsed is not None:
            results.append(parsed)
            continue
        first_cell = cells[0] if cells else line
        if _cbc_label(first_cell):
            unclear_values.append(
                UnclearLabValue(
                    test_name=first_cell[:120],
                    value=" | ".join(cells)[:500] or line[:500],
                    reason=lab_config.ASSESSMENT_NOTES["cbc_value_unclear"],
                )
            )
        elif len(cells) > 1 and _NUMBER_PATTERN.search(line):
            unclear_values.append(
                UnclearLabValue(
                    test_name=first_cell[:120]
                    or lab_config.REFERENCE_GROUP_DISPLAY_LABELS["unknown_cbc_row"],
                    value=" | ".join(cells)[:500],
                    reason=lab_config.ASSESSMENT_NOTES["cbc_label_unknown"],
                )
            )
    normalized_report = _normalize_structured_report(
        StructuredLabReport(
            report_type=None,
            results=results,
            unclear_values=unclear_values,
        )
    )
    return _assign_structured_sections(normalized_report, text)

def _parse_differential_table_row(
    cells: list[str],
    absolute_start: int,
    *,
    cbc: bool,
    unit_column_present: bool = False,
) -> list[StructuredLabResult] | None:
    if absolute_start < 2 or len(cells) <= absolute_start:
        return None
    primary_cells = cells[:absolute_start]
    primary = (
        _parse_cbc_row(
            primary_cells, unit_column_present=unit_column_present
        )
        if cbc
        else _parse_table_result_row(
            primary_cells, unit_column_present=unit_column_present
        )
    )
    if primary is None:
        return None

    absolute_name = (
        f"{_clean_report_test_name(primary.test_name)}"
        f"{lab_config.ABSOLUTE_COUNT_DISPLAY_SUFFIX}"
    )
    absolute = _parse_table_result_row(
        [absolute_name, *cells[absolute_start:]],
        unit_column_present=unit_column_present,
    )
    if absolute is not None:
        absolute = absolute.model_copy(
            update={"printed_name": absolute_name}
        )
    return [primary] + ([absolute] if absolute is not None else [])
