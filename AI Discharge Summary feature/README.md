# AI Discharge Summary Generator

A Python feature that turns patient discharge data into a readable JSON summary
draft. Factual sections are written as sentences from the supplied source fields
only. A local Ollama server running Qwen3 writes just `adviceAndDiet` (when no
`advice` is supplied) and `warningSigns`; `aiSuggested` lists the names of the
fields the AI wrote. It uses only Python's standard library.

See [examples/patient_input.json](examples/patient_input.json) and the summary it
produces, [examples/expected_output.json](examples/expected_output.json).

## Requirements

- Python 3.9+
- Ollama running locally with a Qwen3 model pulled, for example:

  ```powershell
  ollama pull qwen3:0.6b
  ```

## Run

Pass input JSON on standard input:

```powershell
Get-Content -Raw .\patient.json | python ".\AI Discharge Summary feature\main.py"
```

Or pass a file:

```powershell
python ".\AI Discharge Summary feature\main.py" --input .\patient.json
```

## Frontend HTTP API

Start the HMS application from the repository root:

```powershell
uvicorn main:app --reload
```

The unified HMS app accepts one patient JSON object per `POST
/api/discharge-summary`. Each request produces one summary for that input; it
does not read or store other patient records. Omitted, null, blank, and empty
fields are excluded from the model prompt, and `missingInfo` is returned as an
empty array. The feature can also be run separately with
`python ".\AI Discharge Summary feature\server.py"` if needed.

Feature defaults (including the Qwen3 model, Ollama connection, API host/port,
request path, and request size limit) are centralized in
`discharge_summary/config.py`. Edit values there to change defaults.
Environment variables such as `OLLAMA_MODEL` and `OLLAMA_HOST` override the
corresponding defaults when the server starts.

For a frontend hosted on a different origin, set
`DISCHARGE_SUMMARY_CORS_ORIGINS` to its exact origin (comma-separated for
multiple origins), for example `http://localhost:5173`. The server remains
bound to localhost by default.

```javascript
const response = await fetch("http://127.0.0.1:8000/api/discharge-summary", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(patientDischargeData),
});
const summary = await response.json();
```

Set `OLLAMA_HOST` to change the server URL, `OLLAMA_MODEL` to select another
Qwen3 tag, or `OLLAMA_TIMEOUT_SECONDS` to change the request timeout.
The default model is `qwen3:0.6b`; pull the selected model with `ollama pull`
before starting the API server.

The Python API is `discharge_summary.generate_discharge_summary(patient_data)`.
The result follows the required output JSON shape. Invalid input, Ollama errors,
invalid JSON, and invalid model output raise `DischargeSummaryError`.

**This is an AI-generated draft only. A doctor must review and edit it and
explicitly approve it before clinical use. The generator never signs or
approves summaries.**

## Tests

From this directory, run:

```powershell
python -m unittest discover -s tests -v
```
