import json
import importlib
import os
import sys
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from io import BytesIO
from unittest.mock import MagicMock
from unittest.mock import patch
from fastapi.testclient import TestClient
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from discharge_summary.http_api import DischargeSummaryHandler
from discharge_summary.config import (
    API_HOST,
    API_ENDPOINT_PATH,
    API_PORT,
    OLLAMA_MODEL,
    get_api_host,
    get_api_port,
    get_ollama_model,
)
from discharge_summary.models import (
    OUTPUT_KEYS,
    DischargeSummaryError,
    remove_empty_fields,
    validate_ai_output,
    validate_input,
)
from discharge_summary.ollama_client import parse_json_response, process_with_ollama
from discharge_summary.prompt import generate_prompt
from discharge_summary.service import generate_discharge_summary

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


class DischargeSummaryTests(unittest.TestCase):
    def setUp(self):
        self.patient = {
            "age": 46,
            "gender": "female",
            "knownAllergies": ["penicillin"],
            "admissionDate": "2026-03-01",
            "dischargeDate": "2026-03-03",
            "dischargeOutcome": "Discharged home",
            "presentingComplaints": "Fever and cough",
            "pastMedicalHistory": "Asthma",
            "examinationFindings": "Wheezing",
            "diagnosis": "Bronchitis",
            "vitalsAtAdmission": {"temperature": "38 C"},
            "vitalsAtDischarge": {"temperature": "37 C"},
            "investigations": [{"name": "Chest X-ray", "result": "No acute findings"}],
            "treatmentGiven": "Nebulization",
            "procedures": [],
            "courseInHospital": "Improved",
            "conditionAtDischarge": "Stable",
            "dischargeMedicines": [
                {
                    "name": "Example medicine",
                    "dosage": "5 mg",
                    "frequency": "Once daily",
                    "duration": "3 days",
                    "instructions": "Take with food",
                }
            ],
            "advice": "Rest",
            "followUp": "See physician in one week",
            "additionalNotes": "",
        }

    def valid_summary(self):
        return {
            "presentingComplaints": "Fever and cough",
            "historyAndExamination": "Asthma. Wheezing.",
            "finalDiagnosis": "Bronchitis",
            "keyInvestigations": "Chest X-ray: No acute findings",
            "procedures": "",
            "treatmentGiven": "Nebulization",
            "courseInHospital": "Improved",
            "conditionAtDischarge": "Stable",
            "dischargeOutcome": "Discharged home",
            "dischargeMedicines": self.patient["dischargeMedicines"],
            "adviceAndDiet": "Rest",
            "warningSigns": "",
            "followUp": "See physician in one week",
            "aiSuggested": [],
            "missingInfo": [],
        }

    def test_config_provides_defaults_and_environment_overrides(self):
        self.assertEqual(OLLAMA_MODEL, "qwen3:0.6b")
        self.assertEqual(get_api_host(), API_HOST)
        self.assertEqual(get_api_port(), API_PORT)
        with patch.dict(os.environ, {
            "OLLAMA_MODEL": "qwen3:1.7b",
            "DISCHARGE_SUMMARY_PORT": "8123",
        }):
            self.assertEqual(get_ollama_model(), "qwen3:1.7b")
            self.assertEqual(get_api_port(), 8123)

    def test_validates_input_and_removes_blank_values_for_prompt(self):
        patient = dict(self.patient)
        patient["investigations"] = [{"name": "CBC", "result": ""}]
        patient["followUp"] = ""
        patient["advice"] = "   "

        normalized = validate_input(patient)
        filtered = remove_empty_fields(normalized)

        self.assertNotIn("followUp", filtered)
        self.assertNotIn("advice", filtered)
        self.assertEqual(filtered["investigations"], [{"name": "CBC"}])
        self.assertEqual(patient["investigations"], [{"name": "CBC", "result": ""}])

    def test_rejects_invalid_input_types(self):
        patient = dict(self.patient, dischargeMedicines="not a list")
        with self.assertRaises(DischargeSummaryError):
            validate_input(patient)

    def test_parse_json_response_handles_qwen_think_text_and_fences(self):
        response = '<think>Formatting response.</think>\n```json\n{"ok": true}\n```'
        self.assertEqual(parse_json_response(response), {"ok": True})

    @patch("discharge_summary.ollama_client.urlopen")
    def test_ollama_request_uses_qwen3_json_mode(self, urlopen):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = (
            b'{"message":{"content":"{}"}}'
        )
        urlopen.return_value = response

        result = process_with_ollama(
            "prompt",
            model="qwen3:8b",
            host="http://localhost:11434/",
            timeout=10,
        )

        request = urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request.full_url, "http://localhost:11434/api/chat")
        self.assertEqual(payload["model"], "qwen3:8b")
        self.assertEqual(payload["format"], "json")
        self.assertFalse(payload["stream"])
        self.assertEqual(result, "{}")

    @patch("discharge_summary.ollama_client.urlopen")
    def test_ollama_http_error_includes_actionable_server_detail(self, urlopen_mock):
        urlopen_mock.side_effect = HTTPError(
            "http://localhost:11434/api/chat",
            404,
            "Not Found",
            None,
            BytesIO(b'{"error":"model \\"qwen3:1.7b\\" not found, try pulling it first"}'),
        )

        with self.assertRaisesRegex(
            DischargeSummaryError,
            'qwen3:1.7b.*not found.*pulling it first',
        ):
            process_with_ollama("prompt", model="qwen3:1.7b")

    def test_ai_output_validation_requires_requested_text_fields(self):
        fields = ("adviceAndDiet", "warningSigns")
        validated = validate_ai_output(
            {"warningSigns": "Return if worse.", "adviceAndDiet": "Rest.", "extra": 1}, fields
        )
        self.assertEqual(validated, {"warningSigns": "Return if worse.", "adviceAndDiet": "Rest."})

        with self.assertRaises(DischargeSummaryError):
            validate_ai_output({"warningSigns": "Return if worse."}, fields)
        with self.assertRaises(DischargeSummaryError):
            validate_ai_output({"warningSigns": 5, "adviceAndDiet": "Rest."}, fields)

    @patch("discharge_summary.service.process_with_ollama")
    def test_example_input_produces_expected_summary(self, process):
        patient = json.loads((EXAMPLES / "patient_input.json").read_text(encoding="utf-8"))
        expected = json.loads((EXAMPLES / "expected_output.json").read_text(encoding="utf-8"))
        process.return_value = json.dumps(
            {
                "adviceAndDiet": "Rest, drink plenty of fluids and eat a light diet.",
                "warningSigns": "Return immediately for persistent fever or vomiting, "
                "breathing difficulty, bleeding or drowsiness.",
            }
        )

        result = generate_discharge_summary(patient)

        self.assertEqual(result, expected)
        self.assertEqual(list(result), list(OUTPUT_KEYS))

    @patch("discharge_summary.service.process_with_ollama")
    def test_generation_uses_source_facts_and_only_ai_advice(self, process):
        process.return_value = json.dumps(
            {
                "adviceAndDiet": "Invented advice",
                "warningSigns": "return immediately for breathlessness",
                "finalDiagnosis": "Invented diagnosis",
                "dischargeMedicines": [{"name": "Invented medicine"}],
            }
        )
        patient = dict(self.patient, followUp="")

        result = generate_discharge_summary(patient)

        prompt = process.call_args.args[0]
        prompted_patient_data = json.loads(prompt.split("Patient discharge data:\n", 1)[1])
        self.assertNotIn("followUp", prompted_patient_data)
        self.assertNotIn('"adviceAndDiet"', prompt.split("Patient discharge data:\n", 1)[0])
        self.assertEqual(result["finalDiagnosis"], "Bronchitis")
        self.assertEqual(result["keyInvestigations"], "Chest X-ray: no acute findings.")
        self.assertEqual(
            result["historyAndExamination"],
            "46-year-old female with a history of asthma and known allergy to penicillin. "
            "On examination, wheezing.",
        )
        self.assertEqual(
            result["courseInHospital"],
            "Admitted on 2026-03-01 with a temperature of 38 C. Improved. "
            "At discharge on 2026-03-03, temperature was 37 C.",
        )
        self.assertEqual(result["procedures"], "None")
        self.assertEqual(result["dischargeMedicines"], self.patient["dischargeMedicines"])
        self.assertEqual(result["adviceAndDiet"], "Rest.")
        self.assertEqual(result["warningSigns"], "Return immediately for breathlessness.")
        self.assertEqual(result["aiSuggested"], ["warningSigns"])
        self.assertEqual(result["followUp"], "")
        self.assertEqual(result["missingInfo"], [])
        self.assertEqual(set(result), set(OUTPUT_KEYS))

    def test_prompt_disallows_invention_and_requires_reviewable_json(self):
        prompt = generate_prompt(self.patient)
        self.assertIn("Do not invent", prompt)
        self.assertIn("doctor must review", prompt.lower())
        self.assertIn(
            json.dumps(self.patient, ensure_ascii=False, separators=(",", ":")),
            prompt,
        )

    def test_http_endpoint_returns_one_summary_for_one_frontend_payload(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), DischargeSummaryHandler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            request = Request(
                f"http://127.0.0.1:{server.server_port}{API_ENDPOINT_PATH}",
                data=json.dumps(self.patient).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            expected = self.valid_summary()
            with patch("discharge_summary.http_api.generate_discharge_summary", return_value=expected) as generate:
                with urlopen(request, timeout=5) as response:
                    body = json.loads(response.read().decode("utf-8"))

            self.assertEqual(response.status, 200)
            self.assertEqual(body, expected)
            generate.assert_called_once_with(self.patient)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_hms_main_app_exposes_discharge_summary_endpoint(self):
        project_root = str(Path(__file__).resolve().parents[2])
        if project_root not in sys.path:
            sys.path.insert(0, project_root)
        hms_main = importlib.import_module("main")
        client = TestClient(hms_main.app)

        with patch.object(
            hms_main,
            "generate_discharge_summary",
            return_value={"finalDiagnosis": "Bronchitis"},
        ):
            success = client.post(
                API_ENDPOINT_PATH,
                json={"diagnosis": "Bronchitis"},
            )
            invalid_json = client.post(
                API_ENDPOINT_PATH,
                content=b"{",
                headers={"Content-Type": "application/json"},
            )
        invalid_input = client.post(
            API_ENDPOINT_PATH,
            json={"unexpected": "value"},
        )

        self.assertEqual(success.status_code, 200)
        self.assertEqual(success.json(), {"finalDiagnosis": "Bronchitis"})
        self.assertEqual(invalid_json.status_code, 400)
        self.assertEqual(invalid_input.status_code, 422)

    def test_invalid_model_json_is_reported(self):
        with self.assertRaises(DischargeSummaryError):
            parse_json_response("not json")


if __name__ == "__main__":
    unittest.main()
