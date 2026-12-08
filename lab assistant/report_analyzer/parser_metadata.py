import re
import unicodedata
import lab_config
from .models import StructuredLabReport, StructuredLabResult
from .ranges import (
    _normalize_key,
)
def _report_type_from_text(
    text: str, results: list[StructuredLabResult]
) -> str | None:
    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not _is_report_result_stop_line(line)
    ]
    result_positions = [
        index
        for index, line in enumerate(lines)
        if any(
            _normalize_key(item.printed_name or item.test_name)
            in _normalize_key(line)
            and _normalize_key(
                item.printed_value
                if item.printed_value is not None
                else str(item.value)
            )
            in _normalize_key(line)
            for item in results
        )
    ]
    if not result_positions:
        return None

    first_result = min(result_positions)
    header_positions = [
        index
        for index, line in enumerate(lines[:first_result])
        if sum(
            _normalize_key(label) in _normalize_key(line)
            for label in lab_config.REPORT_HEADER_LABELS
            if len(_normalize_key(label)) >= 4
        ) >= 2
    ]
    title_limit = max(header_positions) if header_positions else first_result
    candidates: list[str] = []
    for line in reversed(lines[:title_limit]):
        title = re.sub(r"^\s*\d+\s*[.)-]\s*", "", line).strip()
        key = _normalize_key(title)
        letters = re.findall(r"[A-Za-z]", title)
        if (
            len(letters) < 3
            or not re.search(r"[aeiou]", title, re.IGNORECASE)
            or len(title) > 120
        ):
            continue
        for alias, report_title in lab_config.REPORT_TITLE_ALIASES.items():
            if alias in key:
                return report_title
        if (
            re.search(r"\d|[:=]", title)
            or "\t" in title
            or any(
                _normalize_key(word) in key
                for word in lab_config.LAB_BRANDING_WORDS
            )
            or key
            in {
                _normalize_key(label)
                for label in lab_config.REPORT_HEADER_LABELS
            }
        ):
            continue
        if _section_heading(title):
            candidates.append(title)
    return candidates[0] if candidates else None

def _section_heading(value: str) -> str | None:
    line = unicodedata.normalize("NFKC", value).strip()
    normalized_line = _normalize_key(line)
    if normalized_line in {
        _normalize_key(heading)
        for heading in lab_config.REPORT_SECTION_HEADINGS
    }:
        return re.sub(
            lab_config.TEST_NAME_EDGE_PUNCTUATION_PATTERN,
            "",
            line,
        )
    numbered_heading = False
    if not line or "\t" in line or re.search(r"\d|[:=]", line):
        numbered = re.match(r"^\s*\d+\.\s+(.+)$", line)
        if numbered is None:
            return None
        line = numbered.group(1).strip()
        numbered_heading = True
    line = re.sub(lab_config.TEST_NAME_EDGE_PUNCTUATION_PATTERN, "", line)
    if len(line) > 80 or _normalize_key(line) in {
        _normalize_key(label) for label in lab_config.REPORT_HEADER_LABELS
    }:
        return None
    words = re.findall(r"[A-Za-z]+", line)
    if not words:
        return None
    letters = [character for character in line if character.isalpha()]
    uppercase_heading = bool(letters) and sum(
        character.isupper() for character in letters
    ) / len(letters) >= 0.75
    title_heading = len(words) > 1 and all(
        word[0].isupper() for word in words
    )
    return line if numbered_heading or uppercase_heading or title_heading else None

def _assign_structured_sections(
    report: StructuredLabReport, text: str
) -> StructuredLabReport:
    lines = text.splitlines()
    headings: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        heading = _section_heading(line)
        if heading:
            headings.append((index, heading))
    heading_keys = {_normalize_key(heading) for _, heading in headings}

    assigned: list[StructuredLabResult] = []
    for item in report.results:
        printed_name = item.printed_name or item.test_name
        if _normalize_key(printed_name) in heading_keys:
            continue
        position_name = printed_name
        suffix_key = _normalize_key(lab_config.ABSOLUTE_COUNT_DISPLAY_SUFFIX)
        if _normalize_key(position_name).endswith(suffix_key):
            position_name = position_name[
                : -len(lab_config.ABSOLUTE_COUNT_DISPLAY_SUFFIX)
            ].rstrip()
        result_positions = [
            index
            for index, line in enumerate(lines)
            if _normalize_key(position_name) in _normalize_key(line)
        ]
        result_position = result_positions[0] if result_positions else None
        section = None
        if result_position is not None:
            section = next(
                (
                    heading
                    for index, heading in reversed(headings)
                    if index < result_position
                ),
                None,
            )
        assigned.append(item.model_copy(update={"section": section}))
    return report.model_copy(update={"results": assigned})

_REPORT_RESULT_STOP_LINE = re.compile(
    "|".join(
        f"(?:{pattern})"
        for pattern in lab_config.REPORT_RESULT_STOP_LINE_PATTERNS
    ),
    re.IGNORECASE,
)

def _is_report_result_stop_line(line: str) -> bool:
    return bool(_REPORT_RESULT_STOP_LINE.match(line))
