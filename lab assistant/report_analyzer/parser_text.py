import re
import lab_config
from report_meta import parse_report_dates
from .models import StructuredLabReport, StructuredLabResult, UnclearLabValue
from .ranges import (
    _normalize_key,
    _parse_banded_reference_groups,
    _parse_reference_range,
)
from .parser_cbc import _parse_differential_table_row
from .parser_helpers import _REMARKS_CONTACT_LINE, _REMARKS_STOP_LINE, _absolute_count_header_layout, _has_unit_header, _is_report_header_line, _report_cells
from .parser_metadata import _assign_structured_sections, _is_report_result_stop_line, _section_heading
from .parser_normalization import _normalize_structured_report
from .parser_rows import _NUMBER_PATTERN, _RANGE_PATTERN, _parse_table_result_row, _report_cell_range
def _parse_free_text_result_line(line: str) -> StructuredLabResult | None:
    cleaned = line.strip()
    if not cleaned or cleaned.startswith("[") or _section_heading(cleaned):
        return None
    if ":" in cleaned:
        test_name, remainder = cleaned.split(":", maxsplit=1)
        test_name, remainder = test_name.strip(), remainder.strip()
    else:
        matches = list(_RANGE_PATTERN.finditer(cleaned))
        if not matches:
            value_match = _NUMBER_PATTERN.search(cleaned)
            if value_match is None:
                return None
            test_name = cleaned[:value_match.start()].strip(" :|-")
            unit = cleaned[value_match.end():].strip(" ()")
            if (
                not test_name
                or _normalize_key(test_name)
                in {
                    _normalize_key(label)
                    for label in lab_config.REPORT_HEADER_LABELS
                }
                or len(unit) > 40
            ):
                return None
            return StructuredLabResult(
                test_name=test_name,
                value=value_match.group(0),
                unit=unit or None,
                flag="PENDING_RANGE",
            )
        reference_match = matches[-1]
        before_reference = cleaned[:reference_match.start()].rstrip(" (")
        previous_range = matches[-2] if len(matches) > 1 else None
        if previous_range is not None:
            result_range = previous_range.group(0).strip()
            test_name = cleaned[:previous_range.start()].strip(" :|-")
            unit = cleaned[previous_range.end():reference_match.start()].strip()
            if len(unit) > 40:
                return None
            return StructuredLabResult(
                test_name=test_name,
                value=result_range,
                unit=unit or None,
                reference_range=reference_match.group(0).strip(),
                flag="PENDING_RANGE",
            )
        value_matches = list(_NUMBER_PATTERN.finditer(before_reference))
        if not value_matches:
            return None
        value_match = value_matches[-1]
        test_name = before_reference[:value_match.start()].strip(" :|-")
        raw_value = value_match.group(0)
        unit = re.sub(
            r"\(?\s*N\.\s*$",
            "",
            before_reference[value_match.end():].strip(" ()"),
            flags=re.IGNORECASE,
        ).strip()
        if len(unit) > 40:
            return None
        return StructuredLabResult(
            test_name=test_name,
            value=raw_value,
            unit=unit or None,
            reference_range=reference_match.group(0).strip(),
            flag="PENDING_RANGE",
        )

    range_match = _RANGE_PATTERN.search(remainder)
    reference_range = None
    if range_match:
        reference_range = range_match.group(0).strip()
        result_text = remainder[:range_match.start()].strip(" ()")
        unit_text = remainder[range_match.end():].strip(" ()")
    else:
        reference_match = re.search(r"\(([^()]*)\)\s*$", remainder)
        if reference_match and _report_cell_range(reference_match.group(1)):
            reference_range = reference_match.group(1).strip()
            result_text = remainder[:reference_match.start()].strip()
            unit_text = ""
        else:
            result_text = remainder
            unit_text = ""

    if not test_name or not result_text:
        return None
    number_match = _NUMBER_PATTERN.search(result_text)
    if number_match:
        value = number_match.group(0)
        unit_text = " ".join(
            part for part in (
                result_text[number_match.end():].strip(),
                unit_text,
            ) if part
        )
        unit_text = re.sub(
            r"\(?\s*N\.\s*$", "", unit_text, flags=re.IGNORECASE
        ).strip()
    else:
        value = result_text
    unit_text = unit_text.strip()
    if len(unit_text) > 40:
        return None
    return StructuredLabResult(
        test_name=test_name,
        value=value.strip(),
        unit=unit_text or None,
        reference_range=reference_range,
        flag="PENDING_RANGE",
    )

def parse_text_report(text: str) -> StructuredLabReport:
    """Parse common OCR table layouts without inferring missing result data."""
    lines = text.splitlines()
    results: list[StructuredLabResult] = []
    unclear_values: list[UnclearLabValue] = []
    no_result_tests: list[str] = []
    in_remarks = False
    pending_band_lines: list[str] = []
    pending_result_index: int | None = None
    absolute_count_start: int | None = None
    absolute_starts, absolute_header_lines = _absolute_count_header_layout(lines)
    unit_column_present = _has_unit_header(lines)

    def apply_pending_bands() -> None:
        nonlocal pending_result_index
        if pending_result_index is not None and pending_band_lines:
            bands_text = "\n".join(pending_band_lines)
            if _parse_banded_reference_groups(bands_text):
                results[pending_result_index] = results[
                    pending_result_index
                ].model_copy(update={"reference_range": bands_text})
        pending_band_lines.clear()
        pending_result_index = None

    for line_index, line in enumerate(lines):
        stripped = line.strip()
        if _is_report_result_stop_line(stripped):
            in_remarks = False
            continue
        if any(
            re.match(
                rf"^\s*{re.escape(label)}\s*:",
                stripped,
                re.IGNORECASE,
            )
            for label in lab_config.REMARK_START_LABELS
        ):
            in_remarks = True
            continue
        if in_remarks:
            if _REMARKS_STOP_LINE.match(stripped) or _REMARKS_CONTACT_LINE.search(stripped):
                in_remarks = False
            else:
                continue
        if not stripped or stripped.startswith("[Page"):
            continue
        if line_index in absolute_starts:
            absolute_count_start = absolute_starts[line_index]
        if line_index in absolute_header_lines or _is_report_header_line(stripped):
            continue
        if ":" in stripped:
            band_label, band_range = stripped.split(":", maxsplit=1)
            if (
                pending_result_index is not None
                and _normalize_key(band_label)
                not in lab_config.REFERENCE_GROUP_ALIASES
                and _parse_reference_range(band_range) is not None
            ):
                pending_band_lines.append(stripped)
                continue
        if pending_band_lines:
            apply_pending_bands()
        if parse_report_dates(stripped)["report_date"] is not None:
            continue
        normalized_line = _normalize_key(stripped)
        date_labels = {
            _normalize_key(label)
            for labels in lab_config.DATE_LABELS.values()
            for label in labels
        }
        if re.search(r"\d{4}", stripped) and any(
            normalized_line.startswith(label) for label in date_labels
        ):
            continue
        if any(
            normalized_line.startswith(_normalize_key(label))
            for label in (
                lab_config.PATIENT_AGE_LABELS
                + lab_config.PATIENT_SEX_LABELS
                + lab_config.PATIENT_AGE_SEX_LABELS
            )
        ):
            continue
        normalized_headers = {
            _normalize_key(label) for label in lab_config.REPORT_HEADER_LABELS
        }
        if normalized_line in normalized_headers or (
            not re.search(r"\d", stripped)
            and sum(header in normalized_line for header in normalized_headers) >= 2
        ):
            continue
        if re.search(r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{4}\b", stripped):
            continue

        cells = _report_cells(stripped)
        if absolute_count_start is not None:
            differential_results = _parse_differential_table_row(
                cells,
                absolute_count_start,
                cbc=False,
                unit_column_present=unit_column_present,
            )
            if differential_results is not None:
                results.extend(differential_results)
                pending_result_index = (
                    len(results) - 1
                    if differential_results[-1].reference_range is None
                    else None
                )
                continue
        parsed = (
            _parse_table_result_row(
                cells, unit_column_present=unit_column_present
            )
            if len(cells) > 1
            else None
        )
        if parsed is None:
            parsed = _parse_free_text_result_line(stripped)
        if parsed is not None and parsed.test_name:
            results.append(parsed)
            if parsed.reference_range is None:
                pending_result_index = len(results) - 1
            else:
                pending_result_index = None
        elif len(cells) > 1 and not _section_heading(stripped):
            unclear_values.append(
                UnclearLabValue(
                    test_name=cells[0][:120]
                    or lab_config.REFERENCE_GROUP_DISPLAY_LABELS["unknown_result"],
                    value=" | ".join(cells)[:500],
                    reason=lab_config.ASSESSMENT_NOTES["result_row_unclear"],
                )
            )

    if pending_band_lines:
        apply_pending_bands()

    normalized_report = _normalize_structured_report(
        StructuredLabReport(
            report_type=None,
            results=results,
            unclear_values=unclear_values,
            no_result_tests=no_result_tests,
        )
    )
    return _assign_structured_sections(normalized_report, text)
