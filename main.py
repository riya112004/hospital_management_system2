from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.wsgi import WSGIMiddleware


ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env")

CLINICAL_DIR = ROOT_DIR / "Hospital managemnt system" / "clinical-notes"
LAB_DIR = ROOT_DIR / "lab assistant"
APPOINTMENT_DIR = ROOT_DIR / "appoinment"


def load_module(name: str, path: Path):
    spec = spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load {path}")
    module = module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# Keep each service's original local import paths intact.
for directory in (CLINICAL_DIR, LAB_DIR, APPOINTMENT_DIR):
    service_path = str(directory)
    if service_path not in sys.path:
        sys.path.insert(0, service_path)

clinical_main = load_module("clinical_main", CLINICAL_DIR / "main.py")
lab_main = load_module("lab_main", LAB_DIR / "main.py")
appointment_app_module = load_module(
    "appointment_app",
    APPOINTMENT_DIR / "app.py",
)


app = FastAPI(
    title="Hospital Management System",
    description="Unified hospital management application.",
)

# Preserve the existing standalone Clinical Notes routes.
app.mount("/static", StaticFiles(directory=CLINICAL_DIR / "static"), name="static")
app.include_router(clinical_main.app.router)

# Preserve the existing standalone Lab Assistant API route.
app.include_router(lab_main.app.router)

# Mount the existing Flask appointment application.
app.mount("/appointment", WSGIMiddleware(appointment_app_module.app))
