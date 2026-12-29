"""Command-line entry point for patient history summary generation."""

import argparse
import json
import sys

from patient_history_summary import (
    PatientHistorySummaryError,
    generate_patient_history_summary,
)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate a doctor-reviewable patient history summary."
    )
    parser.add_argument(
        "--input",
        help="Path to input JSON. Reads JSON from standard input when omitted.",
    )
    args = parser.parse_args(argv)

    try:
        if args.input:
            with open(args.input, "r", encoding="utf-8") as input_file:
                patient_data = json.load(input_file)
        else:
            patient_data = json.load(sys.stdin)
        summary = generate_patient_history_summary(patient_data)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    except PatientHistorySummaryError as exc:
        print(f"Patient history summary error: {exc}", file=sys.stderr)
        return 1

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    json.dump(summary, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    print(
        "DRAFT ONLY: A doctor must review this summary before clinical use.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
