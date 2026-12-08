# Hindi and English Transcription

The app records audio in the browser and shows its transcript after recording
stops. Speech recognition runs locally with faster-whisper. Uploaded audio is
held in a temporary directory only for transcription and is removed afterward.
The app does not save audio or transcripts.

## Run locally

```powershell
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload
```

Open `http://127.0.0.1:8000/`.

## `POST /api/transcribe`

Submit `multipart/form-data`:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `file` | File | Yes | Audio in WebM, OGG, MP4, MPEG, WAV, AAC, or FLAC format |
| `language` | Text | No | `auto` (default), `hi`, or `en` |

Example response:

```json
{
  "text": "The recognized words appear here.",
  "language": "en"
}
```

Unsupported audio returns `415`; empty audio returns `400`; files larger than
100 MiB return `413`. The first transcription may download the local model.
