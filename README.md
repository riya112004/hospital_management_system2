# Hospital Management System

This workspace combines the Appointment, Clinical Notes, and Lab Assistant
services behind one FastAPI process.

## Run

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn main:app --reload
```

## Routes

- Clinical Notes UI: `http://127.0.0.1:8000/`
- Clinical transcription API: `POST /api/transcribe`
- Lab report analysis API: `POST /api/analyze-file`
- Appointment application: `http://127.0.0.1:8000/appointment/`

Configure all services in the single root `.env` file:

- `GEMINI_API_KEY` and `GEMINI_MODEL` for Appointment analysis
- `GROQ_API_KEY` and `GROQ_MODEL` for Lab Assistant
- `TESSERACT_CMD` optionally for Lab Assistant OCR

The root `main.py` loads this file before starting the services. Do not commit
`.env`; `.env.example` lists the required setting names without credentials.
The Lab Assistant report endpoint does not require authentication; anyone who
can reach the server can submit a report.
