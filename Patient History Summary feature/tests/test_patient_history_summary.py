import json
import sys
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from patient_history_summary.config import API_ENDPOINT_PATH
from patient_history_summary.models import (
    AIProcessingError,
    InputValidationError,
    remove_empty_values,
    validate_ai_output,
    validate_input,
)
from patient_history_summary.service import generate_patient_history_summary


class PatientHistorySummaryTests(unittest.TestCase):
    def setUp(self):
        self.patient_data = {
            "patient": {"name": "Example Patient", "age": 52},
            "medicalHistory": [{"condition": "Type 2 diabetes"}],
            "medications": [{"name": "Metformin", "dose": "500 mg"}],
        }

    @patch("patient_history_summary.service.process_with_ollama")
    def test_accepts_dynamic_input_and_returns_only_summary(self, process):
        process.return_value = json.dumps(
            {
                "summary": "The record notes type 2 diabetes and metformin use.",
                "missingInformation": ["Laboratory reports were not provided."],
                "flags": {"pendingLabsCount": 1},
                "sections": {"medicalHistory": "Type 2 diabetes"},
            }
        )

        patient_data = {
            **self.patient_data,
            "labReports": [],
            "optionalNotes": None,
        }
        result = generate_patient_history_summary(patient_data)

        prompt = process.call_args.args[0]
        self.assertIn(
            json.dumps(self.patient_data, ensure_ascii=False, separators=(",", ":")),
            prompt,
        )
        self.assertIn("do not infer or invent", prompt.lower())
        self.assertIn("ignore null, blank, empty, or absent fields", prompt.lower())
        self.assertNotIn("missingInformation", prompt)
        self.assertNotIn("labReports", prompt)
        self.assertIn("containing only a non-empty summary string", prompt)
        self.assertEqual(
            result,
            {"summary": "The record notes type 2 diabetes and metformin use."},
        )

    @patch("patient_history_summary.service.process_with_ollama")
    def test_empty_patient_data_returns_empty_summary_without_model_call(self, process):
        result = generate_patient_history_summary({})

        self.assertEqual(result, {"summary": ""})
        process.assert_not_called()

    def test_empty_values_are_removed_but_false_and_zero_are_preserved(self):
        self.assertEqual(
            remove_empty_values(
                {
                    "labReports": [],
                    "optionalNotes": " ",
                    "nullable": None,
                    "age": 0,
                    "smoker": False,
                }
            ),
            {"age": 0, "smoker": False},
        )

    def test_accepts_any_json_shape_and_rejects_non_json_python_values(self):
        self.assertEqual(validate_input([{"customField": "value"}]), [{"customField": "value"}])
        with self.assertRaises(InputValidationError):
            validate_input({"value": object()})

    def test_model_output_contains_summary_only(self):
        with self.assertRaises(AIProcessingError):
            validate_ai_output({"sections": {"history": "Medical history"}})
        self.assertEqual(
            validate_ai_output(
                {
                    "summary": " History. ",
                    "missingInformation": "lab reports",
                    "flags": {"pendingLabsCount": 1},
                    "sections": {
                        "history": "Medical history",
                        "missingInformation": ["unavailable labs"],
                    },
                }
            ),
            {"summary": "History."},
        )

    def test_hms_main_app_exposes_dynamic_patient_history_endpoint(self):
        project_root = str(Path(__file__).resolve().parents[2])
        if project_root not in sys.path:
            sys.path.insert(0, project_root)
        spec = spec_from_file_location(
            "hms_main_patient_history_test",
            Path(project_root) / "main.py",
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        hms_main = module_from_spec(spec)
        sys.modules[spec.name] = hms_main
        spec.loader.exec_module(hms_main)
        client = TestClient(hms_main.app)
        expected = {
            "summary": "History.",
        }

        with patch.object(
            hms_main,
            "generate_patient_history_summary",
            return_value=expected,
        ) as generate:
            response = client.post(API_ENDPOINT_PATH, json=self.patient_data)
            invalid_json = client.post(
                API_ENDPOINT_PATH,
                content=b"{",
                headers={"Content-Type": "application/json"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)
        generate.assert_called_once_with(self.patient_data)
        self.assertEqual(invalid_json.status_code, 400)


if __name__ == "__main__":
    unittest.main()
