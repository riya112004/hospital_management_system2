"""Generate doctor-reviewable summaries from dynamic patient history data."""

import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]
DISCHARGE_SUMMARY_DIR = ROOT_DIR / "AI Discharge Summary feature"
for directory in (ROOT_DIR, DISCHARGE_SUMMARY_DIR):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))

from .models import PatientHistorySummaryError
from .service import generate_patient_history_summary

__all__ = ["PatientHistorySummaryError", "generate_patient_history_summary"]
