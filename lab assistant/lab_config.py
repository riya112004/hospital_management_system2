DATE_LABELS = {
    "registration": (
        "registration date",
        "date of registration",
        "registered date",
        "registered",
        "reg date",
        "reg",
    ),
    "collected": (
        "collection date",
        "date collected",
        "collected",
        "sample collection",
        "sample date",
        "date of sample",
        "sample",
    ),
    "reporting": (
        "reporting date",
        "date reported",
        "validation date",
        "reported",
        "report date",
        "date",
        "authenticated",
        "validated",
        "approved",
        "approved date",
    ),
    "printed": (
        "printed",
        "printed on",
        "printed by",
        "print date",
    ),
}

MONTH_NUMBERS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

SEX_WORDS = {
    "m": "male",
    "male": "male",
    "man": "male",
    "f": "female",
    "female": "female",
    "woman": "female",
}

QUALITATIVE_SCALES = (
    ("Nil", "Trace", "Few", "Some", "Moderate", "Many"),
    ("Negative", "Positive"),
)
QUALITATIVE_SCALE_DIRECTIONS = ("ordered", "none")
QUALITATIVE_VOCABULARY = tuple(
    term for scale in QUALITATIVE_SCALES for term in scale
)
QUALITATIVE_VALUE_ALIASES = {
    "neg": "Negative",
    "nonreactive": "Negative",
    "notdetected": "Negative",
    "absent": "Negative",
    "pos": "Positive",
    "reactive": "Positive",
    "detected": "Positive",
}
OCR_CONFUSABLES = {
    "1": ("i", "l"),
    "!": ("i", "l", ""),
    "|": ("i", "l", ""),
    "i": ("i", "l", "1"),
    "l": ("l", "i", "1"),
}
OCR_REVERSE_TOKEN_CANDIDATES = True
QUALITATIVE_MATCH_THRESHOLD = 0.8
CATEGORICAL_MATCH_THRESHOLD = 0.85
PATIENT_SEX_VALUES = ("female", "male")
REFERENCE_SEX_LABELS = {"female": "Female", "male": "Male"}
REFERENCE_GROUP_DISPLAY_LABELS = {
    "printed_range": "Printed range",
    "unknown_cbc_row": "Unrecognized CBC row",
    "unknown_result": "Unrecognized result",
}
PERCENT_UNITS = ("%",)
SOURCE_FLAGS = ("PENDING_RANGE", "PENDING_REVIEW", "UNCLEAR")
REFERENCE_CONDITIONS = (
    "prepubertal",
    "postmenopausal",
    "ert",
    "oral_contraception",
    "follicular_phase",
    "ovulation_phase",
    "luteal_phase",
    "non_pregnant",
    "pregnant",
    "females_menstruating",
)
CYCLE_REFERENCE_CONDITIONS = (
    REFERENCE_CONDITIONS[4],
    REFERENCE_CONDITIONS[5],
    REFERENCE_CONDITIONS[6],
    REFERENCE_CONDITIONS[9],
)
PREGNANCY_REFERENCE_CONDITIONS = (
    REFERENCE_CONDITIONS[7],
    REFERENCE_CONDITIONS[8],
)
RESULT_FLAGS = {
    "low": "Low",
    "high": "High",
    "normal": "Normal",
    "abnormal": "Abnormal",
    "critical": "Critical",
    "needs_context": "Needs context",
    "not_assessed": "Not assessed",
    "pending_review": "Pending review",
}
ASSESSMENT_CONTEXT_LABELS = {
    "cycle_phase": "cycle phase",
    "pregnancy_status": "pregnancy status",
    "reference_group": "reference group",
}
ASSESSMENT_NOTES = {
    "no_reference_range": "no reference range",
    "unreadable_range": "range could not be read",
    "unknown_qualitative_term": "unknown qualitative term",
    "spelling_variant": "spelling variant of printed range",
    "differs_from_reference": "differs from printed reference",
    "needs_patient_sex": "needs patient sex",
    "needs_patient_age": "needs patient age",
    "consistency_inputs_missing": "consistency check needs source results",
    "consistency_value_mismatch": "reported value does not match configured consistency formula",
    "unknown_band": "unknown configured band",
    "value_outside_bands": "value is not covered by configured bands",
    "on_boundary": "on boundary",
    "patient_age_group": "No reference group applies to patient age.",
    "patient_sex_group": "No reference group applies to patient sex.",
    "condition_status_missing": "Oral contraception group not applied because status is unknown.",
    "condition_excluded": "Oral contraception excluded because status is unknown",
    "unrecognized_unit": "The extracted unit is unrecognized, so this result needs manual review.",
    "unit_unclear": "The printed unit could not be recognized and needs manual review.",
    "ocr_correction": "OCR correction",
    "unreadable_value": "unreadable value",
    "cbc_value_unclear": "CBC row was recognized, but its result value could not be separated confidently.",
    "cbc_label_unknown": "CBC row could not be matched to a known test label.",
    "result_row_unclear": "Result row could not be separated confidently.",
    "invalid_patient_sex": "patient_sex must identify a configured sex value",
    "unspecified_range": "Not specified",
}
NUMBER_FORMAT = {
    "group_separator": ",",
    "decimal_separator": ".",
    "group_size": 3,
}
RANGE_SEPARATORS = ("-", "–", "—", "to")
# A rule names the derived alias and source aliases, with operations interpreted
# by the generic consistency evaluator. Installations can add rules here without
# adding test-specific logic.
CONSISTENCY_RULES = ()
TEST_NAME_ALIASES = {
    "serumalphalantitrypsin": "Alpha-1 Antitrypsin",
    "serumalpha1antitrypsin": "Alpha-1 Antitrypsin",
    "alpha1antitrypsin": "Alpha-1 Antitrypsin",
    "lh": "LH",
    "leutinizing": "LH",
    "leutinizinghormone": "LH",
    "leutinizinghormonelh": "LH",
    "luteinizing": "LH",
    "luteinizinghormone": "LH",
    "luteinizinghormonelh": "LH",
    "luteinisinghormone": "LH",
    "fsh": "FSH",
    "folliclestimulatinghormone": "FSH",
    "folliclestimulatinghormonefsh": "FSH",
    "tsh": "TSH",
    "thyroidstimulatinghormone": "TSH",
    "prolactin": "Prolactin",
    "freetestosterone": "Free Testosterone",
    "freetestosteronebyeclia": "Free Testosterone",
    "redcellcount": "RBC",
    "rbc": "RBC",
    "plateletcount": "Platelets",
    "platelets": "Platelets",
    "tlc": "WBC (TLC)",
    "wbc": "WBC (TLC)",
    "wbctlc": "WBC (TLC)",
    "hba1c": "HbA1c",
    "a1c": "HbA1c",
    "glycosylatedhb": "HbA1c",
    "glycosylatedhbhba1c": "HbA1c",
    "glycatedhemoglobin": "HbA1c",
}
TEST_NAME_WORD_BOUNDARY_PATTERN = r"(?<=[a-z])(?=[A-Z])"
TEST_NAME_EDGE_PUNCTUATION_PATTERN = (
    r"^[\s.,;:!?*：，。！？；]+|[\s.,;:!?*：，。！？；]+$"
)
TEST_NAME_DISPLAY_ALIASES = {
    "serumphosphorus": "Serum Phosphorus",
}
REPORT_TITLE_ALIASES = {
    "completebloodpicture": "Complete Blood Picture (CBC)",
    "completebloodpicturecbc": "Complete Blood Picture (CBC)",
    "completebloodcount": "Complete Blood Count (CBC)",
    "fullbloodcount": "Complete Blood Count (CBC)",
    "glycosylatedhbhba1c": "Glycosylated Hb (HbA1C)",
    "glycosylatedhb": "Glycosylated Hb",
    "glycatedhemoglobin": "Glycated Hemoglobin",
}
METHOD_NAME_ALIASES = {
    "freetestosteronebyeclia": "ECLIA",
}

CBC_LABEL_ALIASES = {
    "absolute neutrophil count": "Absolute Neutrophil Count",
    "absolute neutrophils": "Absolute Neutrophil Count",
    "absolute lymphocyte count": "Absolute Lymphocyte Count",
    "absolute lymphocytes": "Absolute Lymphocyte Count",
    "absolute monocyte count": "Absolute Monocyte Count",
    "absolute monocytes": "Absolute Monocyte Count",
    "absolute eosinophil count": "Absolute Eosinophil Count",
    "absolute eosinophils": "Absolute Eosinophil Count",
    "absolute basophil count": "Absolute Basophil Count",
    "absolute basophils": "Absolute Basophil Count",
    "abs neutrophil count": "Absolute Neutrophil Count",
    "abs neutrophils": "Absolute Neutrophil Count",
    "abs lymphocyte count": "Absolute Lymphocyte Count",
    "abs lymphocytes": "Absolute Lymphocyte Count",
    "abs monocyte count": "Absolute Monocyte Count",
    "abs monocytes": "Absolute Monocyte Count",
    "abs eosinophil count": "Absolute Eosinophil Count",
    "abs eosinophils": "Absolute Eosinophil Count",
    "abs basophil count": "Absolute Basophil Count",
    "abs basophils": "Absolute Basophil Count",
    "abs neut": "Absolute Neutrophil Count",
    "abs lymph": "Absolute Lymphocyte Count",
    "abs mono": "Absolute Monocyte Count",
    "abs eos": "Absolute Eosinophil Count",
    "abs baso": "Absolute Basophil Count",
    "neut abs": "Absolute Neutrophil Count",
    "lymph abs": "Absolute Lymphocyte Count",
    "mono abs": "Absolute Monocyte Count",
    "eos abs": "Absolute Eosinophil Count",
    "baso abs": "Absolute Basophil Count",
    "eosinophils absolute": "Absolute Eosinophil Count",
    "basophils absolute": "Absolute Basophil Count",
    "total leukocyte count": "T.L.C",
    "total leucocyte count": "T.L.C",
    "red cell count": "Redcellcount",
    "red blood cell count": "Redcellcount",
    "rbc count": "Redcellcount",
    "wbc count": "T.L.C",
    "platelet count": "Platelet count",
    "hematocrit": "Hematocrit",
    "haematocrit": "Hematocrit",
    "hemoglobin": "Haemoglobin",
    "haemoglobin": "Haemoglobin",
    "hgb": "Haemoglobin",
    "hb": "Haemoglobin",
    "lymphocytes": "Lymphocytes",
    "lymphocyte": "Lymphocytes",
    "neutrophils": "Segmented",
    "neutrophil": "Segmented",
    "segmented": "Segmented",
    "monocytes": "Monocytes",
    "monocyte": "Monocytes",
    "eosinophils": "Eosinophils",
    "eosinophil": "Eosinophils",
    "basophils": "Basophils",
    "basophil": "Basophils",
    "stab": "Stab",
    "bands": "Stab",
    "mchc": "MCHC",
    "mch": "MCH",
    "mcv": "MCV",
    "rdw": "RDW",
    "tlc": "T.L.C",
    "wbc": "T.L.C",
    "rbc": "Redcellcount",
    "platelets": "Platelet count",
    "platelet": "Platelet count",
    "pcv": "Hematocrit",
    "hct": "Hematocrit",
    "anc": "Absolute Neutrophil Count",
    "alc": "Absolute Lymphocyte Count",
    "amc": "Absolute Monocyte Count",
    "aec": "Absolute Eosinophil Count",
    "abc": "Absolute Basophil Count",
    "mpv": "MPV",
    "pdw": "PDW",
    "pct": "PCT",
}

UNIT_ALIASES = {
    "uluml": "µIU/mL",
    "uiuml": "µIU/mL",
    "miuml": "mIU/mL",
    "muiml": "mIU/mL",
    "mluml": "mIU/mL",
    "103ul": "10^3/µL",
    "x103ul": "10^3/µL",
    "106ul": "10^6/µL",
    "x106ul": "10^6/µL",
}
TEST_SPECIFIC_UNIT_ALIASES = {
    ("x10ul", "rbc"): "10^6/µL",
}
ANALYTE_KEY_ALIASES = {"wbctlc": "tlc"}
KNOWN_REPORT_UNITS = {
    "%",
    "cellsul",
    "cellshpf",
    "hpf",
    "fl",
    "pg",
    "ngml",
    "ngdl",
    "pgml",
    "ugdl",
    "ugml",
    "mgl",
    "mgdl",
    "gl",
    "gdl",
    "iul",
    "ul",
    "iuml",
    "uml",
    "mmhr",
    "mmoll",
    "umoll",
    "nmoll",
    "pmoll",
    "meql",
    "ratio",
    "ml",
    "103ul",
    "106ul",
    "103l",
    "106l",
    "miuml",
}

REFERENCE_GROUP_ALIASES = {
    "male": ("male", None, "Male"),
    "m": ("male", None, "Male"),
    "female": ("female", None, "Female"),
    "f": ("female", None, "Female"),
    "nonpregnant": (None, "non_pregnant", "Non pregnant"),
    "pregnant": (None, "pregnant", "Pregnant"),
    "postmenopausal": (None, "postmenopausal", "Postmenopausal"),
    "prepubertal": (None, "prepubertal", "Prepubertal"),
    "femalesmenstruating": (None, "females_menstruating", "Menstruating"),
    "follicular": (None, "follicular_phase", "Follicular phase"),
    "follicularphase": (None, "follicular_phase", "Follicular phase"),
    "ovulation": (None, "ovulation_phase", "Ovulation phase"),
    "ovulationphase": (None, "ovulation_phase", "Ovulation phase"),
    "luteal": (None, "luteal_phase", "Luteal phase"),
    "lutealphase": (None, "luteal_phase", "Luteal phase"),
    "midcycle": (None, "mid_cycle", "Mid-cycle"),
    "ert": (None, "ert", "ERT"),
    "oralcontraception": (None, "oral_contraception", "Oral contraception"),
    "adult": (None, "adult", "Adult"),
    "children": (None, "prepubertal", "Children"),
    "child": (None, "prepubertal", "Child"),
}
FEMALE_REFERENCE_CONDITIONS = (
    "females_menstruating",
    "non_pregnant",
    "pregnant",
    "postmenopausal",
    "oral_contraception",
    "follicular_phase",
    "ovulation_phase",
    "luteal_phase",
    "mid_cycle",
)
POSTMENOPAUSAL_AGE_MIN = 45
PREPUBERTAL_AGE_MAX = 11
REFERENCE_GROUP_LABEL_PATTERNS = (
    (r"females?[\s-]*menstruating", "femalesmenstruating"),
    (r"oral[\s-]+contraception", "oralcontraception"),
    (r"non[\s-]*pregnant", "nonpregnant"),
    (r"post[\s-]*menopausal", "postmenopausal"),
    (r"pre[\s-]*pubertal", "prepubertal"),
    (r"follicular(?:[\s-]+phase)?", "follicularphase"),
    (r"ovulation(?:[\s-]+phase)?", "ovulationphase"),
    (r"luteal(?:[\s-]+phase)?", "lutealphase"),
    (r"mid[\s-]*cycle", "midcycle"),
    (r"male", "male"),
    (r"female", "female"),
    (r"m", "m"),
    (r"f", "f"),
    (r"pregnant", "pregnant"),
    (r"ERT", "ert"),
    (r"adult", "adult"),
    (r"children", "children"),
    (r"child", "child"),
)

BAND_LABEL_ALIASES = {
    "nondiabetic": "Non Diabetic",
    "goodcontrol": "Good Control",
    "faircontrol": "Fair Control",
    "uncontrolled": "Uncontrolled",
    "prediabetic": "Prediabetic",
}
BAND_FLAGS = {
    "nondiabetic": "Normal",
    "goodcontrol": "High",
    "faircontrol": "High",
    "uncontrolled": "High",
    "prediabetic": "High",
}
OCR_MESSAGES = {"empty_result": "{engine}: no text found"}
RANGE_OPERATORS = {
    "upper_inclusive": ("up to", "at most", "maximum", "max", "<=", "≤"),
    "upper_strict": ("less than", "under", "below", "<"),
    "lower_inclusive": ("at least", "minimum", "min", ">=", "≥"),
    "lower_strict": ("greater than", "more than", "above", ">"),
}
RANGE_NOISE_PREFIXES = ("N.",)
UNREADABLE_RANGE_MARKERS = ("reference range", "range not available", "age-specific")

QUALITATIVE_REFERENCE_ALIASES = {
    "negative": "Negative",
    "positive": "Positive",
}

MISSING_REPORT_VALUES = (
    "pendingrange",
    "pendingreview",
    "unclear",
    "notreported",
    "notperformed",
    "notdone",
    "none",
    "null",
    "na",
)

CBC_HEADINGS = (
    "cbc",
    "complete blood count",
    "full blood count",
    "hemogram",
)
CBC_STATUS_MARKERS = ("H", "L", "HIGH", "LOW", "NORMAL", "*")
CBC_STATUS_MARKER_PATTERN = r"(?:H|L|HIGH|LOW|NORMAL|\*)"
ABSOLUTE_COUNT_HEADER_LABELS = ("absolute count",)
ABSOLUTE_COUNT_RESULT_HEADER_LABELS = ("result",)
ABSOLUTE_COUNT_HEADER_LOOKAHEAD = 2
ABSOLUTE_COUNT_DEFAULT_VALUE_START = 4
ABSOLUTE_COUNT_DISPLAY_SUFFIX = " (absolute)"
REPORT_UNIT_HEADER_LABELS = ("unit", "units")
REPORT_SECTION_HEADINGS = ("Differential Count",)
REPORT_METADATA_MARKERS = ("patient", "collected", "specimen", "report date", "printed")
REPORT_RESULT_STOP_LINE_PATTERNS = (
    r"^\s*Page\s*\d+\s*(?:of|/)\s*\d+(?:\s|$)",
    r"^\s*Printed\s+(?:by|on)\b",
    r"^\s*Reviewed\s+By\b",
    r"^\s*Pt\.?\s*Branch\b",
    r"^\s*Signature\b",
)

LAB_BRANDING_WORDS = ("lab", "labs", "laboratory", "laboratories", "clinic", "hospital", "diagnostic center")
REPORT_HEADER_LABELS = (
    "test",
    "test name",
    "investigation",
    "result",
    "results",
    "unit",
    "units",
    "reference",
    "reference range",
    "ref range",
    "ref.range",
    "normal range",
    "biological reference",
    "patient details",
    "specimen",
    "specimen type",
)
REMARK_START_LABELS = ("remarks", "comments", "notes", "interpretation")
REMARK_STOP_LABELS = (
    "reviewed by",
    "pt branch",
    "page",
    "printed by",
    "printed on",
    "verified by",
    "signature",
    "hotline",
    "riqas",
    "email",
    "e-mail",
)
REMARK_CONTACT_PATTERNS = (
    r"www\.",
    r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}",
)
PATIENT_AGE_LABELS = ("age",)
PATIENT_SEX_LABELS = ("sex", "gender")
PATIENT_AGE_SEX_LABELS = ("age sex",)
