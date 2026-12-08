import re
from datetime import date

import lab_config

_MONTH_PATTERN = "|".join(
    sorted(lab_config.MONTH_NUMBERS, key=len, reverse=True)
)
_DATE_PATTERNS = (
    re.compile(r"(?<!\d)(\d{1,2})\s*([/.-])\s*(\d{1,2})\s*\2\s*(\d{4})(?!\d)"),
    re.compile(
        rf"(?<!\d)(\d{{1,2}})\s*,?\s*({_MONTH_PATTERN})\.?,?\s*(\d{{4}})(?!\d)",
        re.IGNORECASE,
    ),
    re.compile(
        rf"(?<![A-Za-z])({_MONTH_PATTERN})\.?\s+(\d{{1,2}})"
        r"(?:st|nd|rd|th)?[,]?\s+(\d{4})(?!\d)",
        re.IGNORECASE,
    ),
)
def _phrase_pattern(value: str) -> str:
    return r"[\W_]*".join(re.escape(token) for token in value.split())


_REMARKS_START = re.compile(
    rf"^\s*(?:{'|'.join(_phrase_pattern(label) for label in lab_config.REMARK_START_LABELS)})"
    r"\s*:\s*(.*)$",
    re.IGNORECASE,
)
_REMARKS_STOP = re.compile(
    rf"^\s*(?:{'|'.join(_phrase_pattern(label) for label in lab_config.REMARK_STOP_LABELS)})\b",
    re.IGNORECASE,
)
_REMARKS_CONTACT = re.compile(
    "|".join(lab_config.REMARK_CONTACT_PATTERNS), re.IGNORECASE
)
_SEX_WORD_PATTERN = "|".join(
    re.escape(word)
    for word in sorted(lab_config.SEX_WORDS, key=len, reverse=True)
)
_SEX_TOKEN = rf"(?:{_SEX_WORD_PATTERN})"


def _candidate_date(pattern_index: int, match: re.Match[str]) -> date | None:
    if pattern_index == 0:
        day, _, month, year = match.groups()
        values = (int(year), int(month), int(day))
    elif pattern_index == 1:
        day, month, year = match.groups()
        values = (int(year), lab_config.MONTH_NUMBERS[month.casefold()], int(day))
    else:
        month, day, year = match.groups()
        values = (int(year), lab_config.MONTH_NUMBERS[month.casefold()], int(day))

    try:
        return date(*values)
    except ValueError:
        return None


def parse_report_date(text: str) -> tuple[str | None, str | None]:
    dates = parse_report_dates(text)
    return dates["report_date"], dates["report_date_source"]


def _normalized_label_tokens(value: str) -> list[str]:
    return re.findall(r"[a-z]+", value.casefold())


def _contains_label(value: str, synonym: str) -> bool:
    tokens = _normalized_label_tokens(value)
    expected = _normalized_label_tokens(synonym)
    return bool(expected) and any(
        tokens[index:index + len(expected)] == expected
        for index in range(len(tokens) - len(expected) + 1)
    )


def _date_label_kind(*values: str) -> str | None:
    for kind in ("printed", "collected", "registration", "reporting"):
        if any(
            _contains_label(value, synonym)
            for value in values
            for synonym in lab_config.DATE_LABELS[kind]
        ):
            return kind
    return None


def _standalone_date_label_kind(value: str) -> str | None:
    tokens = _normalized_label_tokens(value)
    if not tokens:
        return None
    for kind in ("printed", "collected", "registration", "reporting"):
        for synonym in lab_config.DATE_LABELS[kind]:
            if tokens == _normalized_label_tokens(synonym):
                return kind
    return None


def parse_report_dates(text: str) -> dict[str, str | None]:
    candidates: list[tuple[int, date, str | None]] = []
    for pattern_index, pattern in enumerate(_DATE_PATTERNS):
        for match in pattern.finditer(text):
            parsed = _candidate_date(pattern_index, match)
            if parsed is None:
                continue
            line_start = text.rfind("\n", 0, match.start()) + 1
            line_end = text.find("\n", match.end())
            if line_end == -1:
                line_end = len(text)
            line_before = text[line_start:match.start()]
            line_after = text[match.end():line_end]
            prior_date_ends = [
                prior_match.end()
                for pattern in _DATE_PATTERNS
                for prior_match in pattern.finditer(line_before)
            ]
            label_prefix = line_before[max(prior_date_ends, default=0):]
            previous_line_start = text.rfind("\n", 0, max(0, line_start - 1)) + 1
            previous_line = text[previous_line_start:line_start].strip()
            label_after = re.match(r"\s*[\(\[]([^)\]]+)", line_after)
            label_kind = _date_label_kind(
                label_prefix,
                label_after.group(1) if label_after else "",
            ) or _standalone_date_label_kind(previous_line)
            candidates.append((match.start(), parsed, label_kind))

    candidates.sort(key=lambda candidate: candidate[0])
    dates: dict[str, date | None] = {
        "registration_date": None,
        "collected_date": None,
        "reporting_date": None,
    }
    for _, parsed, kind in candidates:
        field = f"{kind}_date" if kind in ("registration", "collected", "reporting") else None
        if field is not None and dates[field] is None:
            dates[field] = parsed

    selected_field = next(
        (
            field
            for field in ("collected_date", "registration_date", "reporting_date")
            if dates[field] is not None
        ),
        None,
    )
    selected = dates[selected_field] if selected_field is not None else None
    if selected is None:
        first_unlabelled = next(
            (parsed for _, parsed, kind in candidates if kind is None),
            None,
        )
        if first_unlabelled is not None:
            selected = first_unlabelled
            selected_field = "first_found"

    return {
        field: parsed.isoformat() if parsed else None
        for field, parsed in dates.items()
    } | {
        "report_date": selected.isoformat() if selected else None,
        "report_date_source": selected_field,
    }


def extract_remarks(text: str) -> str | None:
    lines = text.splitlines()
    start_index = next(
        (
            index
            for index, line in enumerate(lines)
            if _REMARKS_START.match(line)
        ),
        None,
    )
    if start_index is None:
        return None

    first_line = _REMARKS_START.match(lines[start_index])
    if first_line is None:
        return None
    content = [first_line.group(1)]
    for line in lines[start_index + 1:]:
        if _REMARKS_STOP.match(line) or _REMARKS_CONTACT.search(line):
            break
        content.append(line)

    normalized = [
        re.sub(r"[ \t]+", " ", line).strip()
        for line in content
    ]
    while normalized and not normalized[-1]:
        normalized.pop()
    if normalized and re.fullmatch(r"\d+", normalized[-1]):
        normalized.pop()

    remarks = " ".join(line for line in normalized if line)
    remarks = re.sub(r"[ \t]+", " ", remarks).strip()
    return remarks[:2000] or None


def parse_patient_context(text: str) -> tuple[str | None, int | None]:
    sexes: set[str] = set()
    ages: set[int] = set()
    sex_labels = "|".join(
        re.escape(label)
        for label in sorted(lab_config.PATIENT_SEX_LABELS, key=len, reverse=True)
    )
    age_labels = "|".join(
        re.escape(label)
        for label in sorted(lab_config.PATIENT_AGE_LABELS, key=len, reverse=True)
    )
    age_sex_labels = "|".join(
        _phrase_pattern(label)
        for label in sorted(
            lab_config.PATIENT_AGE_SEX_LABELS, key=len, reverse=True
        )
    )
    age_headers = "|".join(
        sorted(
            (age_labels, age_sex_labels),
            key=len,
            reverse=True,
        )
    )
    sex_labels = "|".join(
        re.escape(label)
        for label in sorted(lab_config.PATIENT_SEX_LABELS, key=len, reverse=True)
    )
    labeled_sex = re.compile(
        rf"\b(?:{sex_labels})\s*[:#-]?\s*({_SEX_TOKEN})\b",
        re.IGNORECASE,
    )
    age_label = re.compile(
        rf"\b(?:{age_headers})\s*[:#-]?\s*(\d{{1,3}})"
        r"(?:\s*(?:years?|yrs?|y)\b)?",
        re.IGNORECASE,
    )
    age_sex = re.compile(
        rf"\b(\d{{1,3}})\s*(?:years?|yrs?|y)\s*[/,]\s*({_SEX_TOKEN})\b",
        re.IGNORECASE,
    )
    sex_age = re.compile(
        rf"\b({_SEX_TOKEN})\s*[-,/]?\s*(\d{{1,3}})\s*"
        r"(?:years?|yrs?|y)\b",
        re.IGNORECASE,
    )
    labeled_age_sex = re.compile(
        rf"\b(?:{age_sex_labels})\s*[:#-]?\s*(\d{{1,3}})\s*"
        rf"(?:years?|yrs?|y)\s*[/,]\s*({_SEX_TOKEN})\b",
        re.IGNORECASE,
    )

    for match in labeled_sex.finditer(text):
        sexes.add(lab_config.SEX_WORDS[match.group(1).casefold()])
    for match in age_sex.finditer(text):
        ages.add(int(match.group(1)))
        sexes.add(lab_config.SEX_WORDS[match.group(2).casefold()])
    for match in sex_age.finditer(text):
        sexes.add(lab_config.SEX_WORDS[match.group(1).casefold()])
        ages.add(int(match.group(2)))
    for match in labeled_age_sex.finditer(text):
        ages.add(int(match.group(1)))
        sexes.add(lab_config.SEX_WORDS[match.group(2).casefold()])
    for match in age_label.finditer(text):
        ages.add(int(match.group(1)))

    for line in text.splitlines():
        standalone_age = re.fullmatch(
            r"\s*(\d{1,3})\s*(?:years?|yrs?|y)\s*", line, re.IGNORECASE
        )
        if standalone_age:
            ages.add(int(standalone_age.group(1)))

    resolved_age = next(iter(ages)) if len(ages) == 1 else None
    if resolved_age is not None and resolved_age > 130:
        resolved_age = None
    resolved_sex = next(iter(sexes)) if len(sexes) == 1 else None
    return resolved_sex, resolved_age
