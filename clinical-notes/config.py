import os
from pathlib import Path


APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
# Recording metadata and transcripts stay private, outside the static folder.
RECORDINGS_DIR = Path(
    os.environ.get("CLINICAL_RECORDINGS_DIR", APP_DIR / "data" / "recordings")
)
# Audio is stored under the existing /static mount so the UI can play it back.
RECORDINGS_AUDIO_DIR = STATIC_DIR / "recordings"
RECORDINGS_AUDIO_URL = "/static/recordings"

APP_TITLE = "Hindi and English Transcription"
APP_DESCRIPTION = "Record audio and transcribe it locally."
MAX_AUDIO_BYTES = 100 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024
WHISPER_MODEL_SIZE = "small"
WHISPER_CPU_THREADS = os.cpu_count() or 4
FINAL_BEAM_SIZE = int(os.environ.get("FINAL_BEAM_SIZE", "5"))
HINDI_PROMPT = "Hindi conversation with occasional English words."

ALLOWED_AUDIO_TYPES = {
    "audio/aac": "aac",
    "audio/flac": "flac",
    "audio/mp4": "m4a",
    "audio/mpeg": "mp3",
    "audio/ogg": "ogg",
    "audio/wav": "wav",
    "audio/webm": "webm",
    "audio/x-m4a": "m4a",
    "audio/x-wav": "wav",
}
