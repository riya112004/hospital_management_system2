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
# Whisper large-v3 gives the final text: it handles Hindi, Hinglish and English
# medical terms far better than "small", at a higher CPU and RAM cost.
WHISPER_MODEL_SIZE = os.environ.get("WHISPER_MODEL_SIZE", "large-v3")
# Models are downloaded to and loaded from this folder.
MODEL_DIR = Path(os.environ.get("CLINICAL_MODEL_DIR", APP_DIR.parent / ".models"))
CPU_COUNT = os.cpu_count() or 4
# Greedy decoding: beam search multiplies large-v3's CPU cost on Hindi.
FINAL_BEAM_SIZE = int(os.environ.get("FINAL_BEAM_SIZE", "1"))
# Uploaded files are split by voice activity and decoded in batches.
UPLOAD_BATCH_SIZE = int(os.environ.get("UPLOAD_BATCH_SIZE", "4"))
# Written the way the transcript should look: Hindi in Devanagari, medicine
# and test names in English. Whisper continues in the style of its prompt.
# Devanagari costs about one token per character and Whisper allows only 448
# tokens for prompt plus output, so the prompt is kept short.
HINDI_PROMPT = "डॉक्टर और मरीज़ की बातचीत। दवाई जैसे Paracetamol।"
# With language "auto", English is used only when it clearly dominates the
# speech; mixed Hindi-English speech is transcribed as Hindi. Whisper never
# picks a third language.
ENGLISH_SHARE_THRESHOLD = float(os.environ.get("ENGLISH_SHARE_THRESHOLD", "0.8"))
# Hindi needs about 11 Whisper tokens per second of speech (99th percentile:
# 21). Capping output well above that stops runaway repetition loops.
MAX_TOKENS_PER_SECOND = 25


def _env_float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


# Real-time streaming. The browser sends 16 kHz mono 16-bit PCM over WebSocket.
STREAM_SAMPLE_RATE = 16000
# A fast model shows provisional words while the user speaks. On a 4-core
# CPU "tiny" shows words within a few seconds; "base" is more accurate but
# about twice as slow. The final text always comes from WHISPER_MODEL_SIZE.
PARTIAL_MODEL_SIZE = "tiny"        # provisional transcription
PARTIAL_CPU_THREADS = int(os.environ.get("PARTIAL_CPU_THREADS", "2"))
# The accurate model gets the remaining cores. Giving it every core as well
# oversubscribes the CPU and starves the fast model, so live words lag far
# behind the speaker while large-v3 is busy.
WHISPER_CPU_THREADS = int(
    os.environ.get(
        "WHISPER_CPU_THREADS", max(1, CPU_COUNT - PARTIAL_CPU_THREADS)
    )
)
# The accurate model replaces them, one batch of speech at a time.
STREAM_FINAL_BEAM_SIZE = int(os.environ.get("STREAM_FINAL_BEAM_SIZE", "1"))
# Re-run the provisional pass after at least this much new audio.
PARTIAL_STEP_SECONDS = _env_float("PARTIAL_STEP_SECONDS", 0.4)
# Live audio is split at pauses into short segments. The fast model only ever
# re-reads the current segment, so its cost per update stays small and words
# keep up with the speaker.
BATCH_TARGET_SECONDS = _env_float("BATCH_TARGET_SECONDS", 4.0)
BATCH_MAX_SECONDS = _env_float("BATCH_MAX_SECONDS", 8.0)
# Whisper always encodes a 30 s window, so the accurate model merges every
# segment waiting in its queue, up to this length, into one decode.
FINAL_MERGE_SECONDS = _env_float("FINAL_MERGE_SECONDS", 28.0)
# A gap at least this long is a safe place to cut between words.
MIN_PAUSE_SECONDS = _env_float("MIN_PAUSE_SECONDS", 0.5)
# After a pause this long, finalize what was said even if the batch is short.
LONG_PAUSE_SECONDS = _env_float("LONG_PAUSE_SECONDS", 1.0)
# Earlier final text passed as context; short, to leave room for new text.
PROMPT_CONTEXT_CHARS = 60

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
