"""Turn structured source fields into readable discharge summary text.

Everything here only rephrases supplied data; nothing clinical is added.
"""

import re
from collections.abc import Mapping


# Values that clinicians commonly enter to mean "nothing to report".
NONE_VALUES = {
    "-",
    "--",
    "na",
    "n/a",
    "nad",
    "nil",
    "nka",
    "nkda",
    "nkfda",
    "no",
    "no allergies",
    "no known allergies",
    "no known drug allergies",
    "no past medical history",
    "no significant history",
    "no significant past medical history",
    "none",
    "none known",
    "not applicable",
    "not significant",
    "unremarkable",
}

_VITAL_LABELS = {
    "temperature": "temperature",
    "temp": "temperature",
    "pulse": "pulse",
    "pulserate": "pulse",
    "heartrate": "pulse",
    "hr": "pulse",
    "bp": "BP",
    "bloodpressure": "BP",
    "rr": "respiratory rate",
    "respiratoryrate": "respiratory rate",
    "resprate": "respiratory rate",
    "spo2": "SpO2",
    "oxygensaturation": "SpO2",
    "o2sat": "SpO2",
    "grbs": "GRBS",
    "rbs": "RBS",
    "weight": "weight",
}

_FIRST_VITAL = {"admission": "a {label} of {value}", "discharge": "{label} was {value}"}
_PLAIN_VITALS = {"admission": "vitals of {value}", "discharge": "vitals were {value}"}

_GENDERS = {"m": "male", "male": "male", "f": "female", "female": "female"}


def is_present(value):
    return not (
        value is None
        or (isinstance(value, str) and not value.strip())
        or value == []
        or value == {}
    )


def is_none_value(value):
    if isinstance(value, list):
        return bool(value) and all(is_none_value(item) for item in value)
    if not isinstance(value, str):
        return False
    return " ".join(value.lower().split()).rstrip(".") in NONE_VALUES


def text(value):
    """Render any JSON value as plain text."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, Mapping):
        parts = [f"{_label(key)}: {text(item)}" for key, item in value.items() if text(item)]
        return "; ".join(parts)
    if isinstance(value, list):
        return join_words([text(item) for item in value])
    return str(value)


def join_words(items):
    """Join as 'a', 'a and b' or 'a, b and c'."""
    items = [item for item in items if item]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def lower_first(value):
    """Lower-case an ordinary capitalized first word, leaving acronyms like CBC or Hb."""
    match = re.match(r"([A-Za-z]+)(.*)", value, re.DOTALL)
    if match:
        word, rest = match.groups()
        ordinary = len(word) > 2 or word.lower() in {"no", "on", "in", "at", "of"}
        if ordinary and word[0].isupper() and word[1:].islower():
            return word.lower() + rest
    return value


def sentence(value):
    """Capitalize and end with a full stop."""
    result = text(value).rstrip(",;:").strip()
    if not result:
        return ""
    if result[0].islower():
        result = result[0].upper() + result[1:]
    if result[-1] not in ".!?":
        result += "."
    return result


def paragraph(*parts):
    return " ".join(filter(None, (sentence(part) for part in parts)))


def plain_list(value):
    """Short labels such as a diagnosis: comma-separated, no full stop."""
    if isinstance(value, list):
        return ", ".join(filter(None, (text(item) for item in value)))
    return text(value)


def history_and_examination(data):
    subject = _subject(data["age"], data["gender"])
    qualifiers = [_history_phrase(data["pastMedicalHistory"]), _allergy_phrase(data["knownAllergies"])]
    qualifiers = [item for item in qualifiers if item]
    demographics = ""
    if subject or qualifiers:
        demographics = (subject or "patient") + (
            " with " + join_words(qualifiers) if qualifiers else ""
        )
    examination = ""
    if is_present(data["examinationFindings"]):
        examination = "On examination, " + lower_first(text(data["examinationFindings"]))
    return paragraph(demographics, examination, data["additionalNotes"])


def investigations(items):
    entries = []
    for item in items or []:
        name, result = text(item.get("name")), text(item.get("result"))
        if name and result:
            entries.append(f"{name}: {lower_first(result)}")
        elif name or result:
            entries.append(name or f"Result: {result}")
    return paragraph(*entries)


def course_in_hospital(data):
    admitted_on = text(data["admissionDate"])
    discharged_on = text(data["dischargeDate"])
    admission_vitals = _vitals_phrase(data["vitalsAtAdmission"], "admission")
    discharge_vitals = _vitals_phrase(data["vitalsAtDischarge"], "discharge")

    if admitted_on and admission_vitals:
        opening = f"Admitted on {admitted_on} with {admission_vitals}"
    elif admitted_on:
        opening = f"Admitted on {admitted_on}"
    elif admission_vitals:
        opening = f"At admission, the patient had {admission_vitals}"
    else:
        opening = ""

    if discharged_on and discharge_vitals:
        closing = f"At discharge on {discharged_on}, {discharge_vitals}"
    elif discharged_on:
        closing = f"Discharged on {discharged_on}"
    elif discharge_vitals:
        closing = f"At discharge, {discharge_vitals}"
    else:
        closing = ""

    return paragraph(opening, data["courseInHospital"], closing)


def _subject(age, gender):
    gender_text = text(gender)
    gender_text = _GENDERS.get(gender_text.lower(), gender_text)
    age_text = text(age)
    years = re.fullmatch(
        r"(\d+(?:\.\d+)?)\s*(?:y|yr|yrs|year|years)?(?:\s*old)?", age_text, re.IGNORECASE
    )
    if years:
        return f"{years.group(1)}-year-old {gender_text or 'patient'}"
    if age_text:
        return f"{gender_text or 'patient'} aged {age_text}"
    return gender_text


def _history_phrase(history):
    if is_none_value(history):
        return "no significant past medical history"
    if not is_present(history):
        return ""
    history_text = lower_first(text(history))
    if "history" in history_text.lower():
        return history_text
    return f"a history of {history_text}"


def _allergy_phrase(allergies):
    if is_none_value(allergies):
        return "no known allergies"
    if not is_present(allergies):
        return ""
    if isinstance(allergies, list):
        names = [lower_first(text(item)) for item in allergies if text(item)]
        allergy_text, count = join_words(names), len(names)
    else:
        allergy_text, count = lower_first(text(allergies)), 1
    if "allerg" in allergy_text.lower():
        return allergy_text
    return f"known {'allergies' if count > 1 else 'allergy'} to {allergy_text}"


def _vitals_phrase(vitals, stage):
    if isinstance(vitals, Mapping):
        items = [(_vital_label(key), text(value)) for key, value in vitals.items()]
        items = [(label, value) for label, value in items if value]
        if not items:
            return ""
        first_label, first_value = items[0]
        parts = [_FIRST_VITAL[stage].format(label=first_label, value=first_value)]
        parts += [f"{label} {value}" for label, value in items[1:]]
        return join_words(parts)
    value = text(vitals)
    return _PLAIN_VITALS[stage].format(value=value) if value else ""


def _vital_label(key):
    normalized = re.sub(r"[^a-z0-9]", "", str(key).lower())
    return _VITAL_LABELS.get(normalized, _label(key))


def _label(key):
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(key)).replace("_", " ")
    return spaced.lower()
