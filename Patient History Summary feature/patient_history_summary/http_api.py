"""HTTP endpoint for frontend patient history data."""

import json
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

from .config import API_ENDPOINT_PATH, MAX_REQUEST_BYTES, get_cors_origins
from .models import InputValidationError, PatientHistorySummaryError
from .service import generate_patient_history_summary


class PatientHistorySummaryHandler(BaseHTTPRequestHandler):
    """Accept one dynamic JSON patient record and return its summary."""

    def do_OPTIONS(self):
        if urlsplit(self.path).path != API_ENDPOINT_PATH:
            self._send_json(404, {"error": "Endpoint not found."})
            return
        if not self._origin_is_allowed():
            self._send_json(403, {"error": "Frontend origin is not allowed."})
            return
        self.send_response(204)
        self._add_cors_headers()
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        if urlsplit(self.path).path != API_ENDPOINT_PATH:
            self._send_json(404, {"error": "Endpoint not found."})
            return
        if not self._origin_is_allowed():
            self._send_json(403, {"error": "Frontend origin is not allowed."})
            return
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            self._send_json(415, {"error": "Content-Type must be application/json."})
            return
        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json(400, {"error": "A valid Content-Length header is required."})
            return
        if content_length < 0:
            self._send_json(400, {"error": "Content-Length cannot be negative."})
            return
        if content_length > MAX_REQUEST_BYTES:
            self._send_json(413, {"error": "Request body is too large."})
            return

        try:
            patient_data = json.loads(self.rfile.read(content_length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Request body must contain valid JSON."})
            return

        try:
            summary = generate_patient_history_summary(patient_data)
        except InputValidationError as exc:
            self._send_json(422, {"error": str(exc)})
            return
        except PatientHistorySummaryError as exc:
            self._send_json(502, {"error": str(exc)})
            return

        self._send_json(200, summary)

    def _origin_is_allowed(self):
        origin = self.headers.get("Origin")
        if not origin:
            return True

        try:
            parsed_origin = urlsplit(origin)
        except ValueError:
            return False
        if (
            parsed_origin.scheme == "http"
            and not parsed_origin.path
            and not parsed_origin.query
            and not parsed_origin.fragment
            and parsed_origin.netloc.lower() == self.headers.get("Host", "").lower()
        ):
            return True
        return origin in get_cors_origins()

    def _add_cors_headers(self):
        origin = self.headers.get("Origin")
        if origin and self._origin_is_allowed():
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._add_cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format_string, *args):
        return
