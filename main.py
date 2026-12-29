import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.wsgi import WSGIMiddleware


ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env")

CLINICAL_DIR = ROOT_DIR / "clinical-notes"
LAB_DIR = ROOT_DIR / "lab assistant"
APPOINTMENT_DIR = ROOT_DIR / "appoinment"
DISCHARGE_SUMMARY_DIR = ROOT_DIR / "AI Discharge Summary feature"
PATIENT_HISTORY_DIR = ROOT_DIR / "Patient History Summary feature"


def load_module(name: str, path: Path):
    spec = spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load {path}")
    module = module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# Keep each service's original local import paths intact.
for directory in (
    CLINICAL_DIR,
    LAB_DIR,
    APPOINTMENT_DIR,
    DISCHARGE_SUMMARY_DIR,
    PATIENT_HISTORY_DIR,
):
    service_path = str(directory)
    if service_path not in sys.path:
        sys.path.insert(0, service_path)

clinical_main = load_module("clinical_main", CLINICAL_DIR / "main.py")
lab_main = load_module("lab_main", LAB_DIR / "main.py")
appointment_app_module = load_module(
    "appointment_app",
    APPOINTMENT_DIR / "app.py",
)

from discharge_summary.config import (
    API_ENDPOINT_PATH,
    MAX_REQUEST_BYTES,
    get_cors_origins,
)
from discharge_summary.models import AIProcessingError, InputValidationError
from discharge_summary.service import generate_discharge_summary
from patient_history_summary.config import (
    API_ENDPOINT_PATH as PATIENT_HISTORY_API_ENDPOINT_PATH,
    MAX_REQUEST_BYTES as PATIENT_HISTORY_MAX_REQUEST_BYTES,
)
from patient_history_summary.models import (
    AIProcessingError as PatientHistoryAIProcessingError,
    InputValidationError as PatientHistoryInputValidationError,
)
from patient_history_summary.service import generate_patient_history_summary


app = FastAPI(
    title="Hospital Management System",
    description="Unified hospital management application.",
)

cors_origins = sorted(get_cors_origins())
if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_methods=["POST"],
        allow_headers=["Content-Type"],
    )

# Preserve the existing standalone Clinical Notes routes.
app.mount("/static", StaticFiles(directory=CLINICAL_DIR / "static"), name="static")
app.include_router(clinical_main.app.router)

# Preserve the existing standalone Lab Assistant API route.
app.include_router(lab_main.app.router)

# Mount the existing Flask appointment application at both paths.
app.mount("/appointment", WSGIMiddleware(appointment_app_module.app))
app.mount(
    "/api/appointment",
    WSGIMiddleware(appointment_app_module.app),
    name="appointment_api",
)


@app.post(API_ENDPOINT_PATH)
async def create_discharge_summary(request: Request):
    """Generate one discharge summary from the frontend's JSON payload."""
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        return JSONResponse(
            {"error": "Content-Type must be application/json."},
            status_code=415,
        )

    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_length = int(content_length)
        except ValueError:
            return JSONResponse(
                {"error": "A valid Content-Length header is required."},
                status_code=400,
            )
        if declared_length < 0:
            return JSONResponse(
                {"error": "Content-Length cannot be negative."},
                status_code=400,
            )
        if declared_length > MAX_REQUEST_BYTES:
            return JSONResponse(
                {"error": "Request body is too large."},
                status_code=413,
            )

    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_REQUEST_BYTES:
            return JSONResponse(
                {"error": "Request body is too large."},
                status_code=413,
            )

    try:
        patient_data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JSONResponse(
            {"error": "Request body must contain valid JSON."},
            status_code=400,
        )

    try:
        summary = await run_in_threadpool(
            generate_discharge_summary,
            patient_data,
        )
    except InputValidationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    except AIProcessingError as exc:
        return JSONResponse({"error": str(exc)}, status_code=502)

    return summary


@app.post(PATIENT_HISTORY_API_ENDPOINT_PATH)
async def create_patient_history_summary(request: Request):
    """Generate one patient history summary from a dynamic frontend JSON payload."""
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        return JSONResponse(
            {"error": "Content-Type must be application/json."},
            status_code=415,
        )

    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_length = int(content_length)
        except ValueError:
            return JSONResponse(
                {"error": "A valid Content-Length header is required."},
                status_code=400,
            )
        if declared_length < 0:
            return JSONResponse(
                {"error": "Content-Length cannot be negative."},
                status_code=400,
            )
        if declared_length > PATIENT_HISTORY_MAX_REQUEST_BYTES:
            return JSONResponse(
                {"error": "Request body is too large."},
                status_code=413,
            )

    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > PATIENT_HISTORY_MAX_REQUEST_BYTES:
            return JSONResponse(
                {"error": "Request body is too large."},
                status_code=413,
            )

    try:
        patient_data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JSONResponse(
            {"error": "Request body must contain valid JSON."},
            status_code=400,
        )

    try:
        summary = await run_in_threadpool(
            generate_patient_history_summary,
            patient_data,
        )
    except PatientHistoryInputValidationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    except PatientHistoryAIProcessingError as exc:
        return JSONResponse({"error": str(exc)}, status_code=502)

    return summary
