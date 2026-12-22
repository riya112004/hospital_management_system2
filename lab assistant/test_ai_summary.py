import os
import unittest
from unittest.mock import patch

from report_analyzer import ai_summary


class _PayloadTooLargeResponse:
    status_code = 413
    is_error = True


class _FakeAsyncClient:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, *args, **kwargs):
        return _PayloadTooLargeResponse()


class AISummaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_groq_payload_too_large_is_reported_as_input_too_large(self):
        with (
            patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}),
            patch.object(ai_summary.httpx, "AsyncClient", _FakeAsyncClient),
        ):
            with self.assertRaisesRegex(
                ai_summary.AIInputTooLargeError, "too large"
            ):
                await ai_summary.generate_doctor_summary(
                    extracted_text="A short report",
                    report_type=None,
                    patient_age=None,
                    patient_sex=None,
                    ocr_used=False,
                    results=[],
                    unclear_values=[],
                    no_result_tests=[],
                    lab_remarks=None,
                )


if __name__ == "__main__":
    unittest.main()
