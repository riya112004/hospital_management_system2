# Patient History Summary

Generates a concise, doctor-reviewable summary from the patient JSON sent by
the frontend. Input fields are not fixed: nested objects, arrays, extra fields,
and partial records are accepted. The summary uses only supplied facts;
missing, blank, null, and empty values are ignored and are not listed in the
response. If there is no usable patient data, the response contains an empty
`summary` string.

The feature uses the same Ollama client and `OLLAMA_MODEL` configuration as
the discharge summary feature. The default model is `qwen3:0.6b`.

## Frontend API

Run the unified HMS application from the repository root:

```powershell
uvicorn main:app --reload
```

Send one patient record per request:

```javascript
const response = await fetch(
  "http://127.0.0.1:8000/api/patient-history-summary",
  {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patientHistoryData),
  },
);
const result = await response.json();
```

The response contains only a `summary` string. Flags, metadata, and other
model-generated fields are discarded. A missing lab report or any other absent
section does not fail the request.

For a frontend on another origin, add its exact origin to
`DISCHARGE_SUMMARY_CORS_ORIGINS` in the root `.env` file.

## Standalone use

The HTTP API can also run independently:

```powershell
python ".\Patient History Summary feature\server.py"
```

Generate a summary from a JSON file:

```powershell
python ".\Patient History Summary feature\main.py" --input ".\Patient History Summary feature\examples\patient_history_input.json"
```

## Tests

From this directory:

```powershell
python -m unittest discover -s tests -v
```

This output is an AI-generated draft, not a diagnosis or treatment plan. A
doctor must review it before clinical use.
