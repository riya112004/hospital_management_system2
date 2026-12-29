import os
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from model_config import get_model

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
# Conversations mix Hindi and English, so a multilingual model is used: it
# writes Hindi in Devanagari and English words in Latin script. Hindi-only
# fine-tunes write English sentences in Devanagari ("आई एम प्रिस्क्राइबिंग").
# large-v3-turbo (OpenAI's latest Whisper) has large-v3's encoder with a
# 4-layer decoder instead of 32, so it decodes several times faster with
# close to large-v3 accuracy. Set "large-v3" for the slower original.
WHISPER_MODEL_SIZE = get_model("WHISPER_MODEL_SIZE")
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
# English words inside Hindi sentences stay in Latin script, as here.
HINDI_PROMPT = "डॉक्टर और मरीज़ की बातचीत। Doctor, मुझे fever और headache है। दवाई Paracetamol।"
# What language "auto" decodes as. Conversations mix Hindi and English, and
# "hi" with the prompt above writes both correctly: Hindi in Devanagari,
# English sentences in Latin script. Decoding as English is the dangerous
# choice: Whisper then translates the Hindi into English or loops on it, and
# per-batch detection picked English for mixed speech in testing. "hi" also
# skips a detection pass per decode. Set "detect" to choose Hindi or English
# for each piece of audio instead.
AUTO_LANGUAGE = os.environ.get("AUTO_LANGUAGE", "hi")
# With AUTO_LANGUAGE "detect", English is used only when it clearly dominates
# the speech. Whisper never picks a third language.
ENGLISH_SHARE_THRESHOLD = float(os.environ.get("ENGLISH_SHARE_THRESHOLD", "0.8"))
# Hindi needs about 11 Whisper tokens per second of speech (99th percentile:
# 21). Capping output well above that stops runaway repetition loops.
MAX_TOKENS_PER_SECOND = 25


def _env_float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


# Real-time streaming. The browser sends 16 kHz mono 16-bit PCM over WebSocket.
STREAM_SAMPLE_RATE = 16000
def _env_bool(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes"}


# Model that writes live-stream text. By default the same model as uploads,
# sharing one copy in memory. If the server's CPU cannot keep up (text falls
# further behind the longer people talk), a smaller multilingual model such
# as "small" or "medium" is faster at some cost in Hindi accuracy.
STREAM_MODEL = get_model("STREAM_MODEL", WHISPER_MODEL_SIZE)
# Optional quick provisional words from a second, tiny model. Off by default:
# "tiny" cannot write Hindi (it produced syllable loops such as "पाई पर प")
# and its decodes take CPU away from the model above.
LIVE_PARTIALS = _env_bool("LIVE_PARTIALS", False)
PARTIAL_MODEL_SIZE = get_model("PARTIAL_MODEL_SIZE")
PARTIAL_CPU_THREADS = int(os.environ.get("PARTIAL_CPU_THREADS", "2"))
# Threads per model. Without live partials the stream model gets every core;
# with them it leaves PARTIAL_CPU_THREADS free, so the two never fight over
# the same cores.
WHISPER_CPU_THREADS = int(os.environ.get("WHISPER_CPU_THREADS", CPU_COUNT))
STREAM_CPU_THREADS = int(
    os.environ.get(
        "STREAM_CPU_THREADS",
        max(1, CPU_COUNT - PARTIAL_CPU_THREADS) if LIVE_PARTIALS else CPU_COUNT,
    )
)
# The accurate model replaces them, one batch of speech at a time.
STREAM_FINAL_BEAM_SIZE = int(os.environ.get("STREAM_FINAL_BEAM_SIZE", "1"))
# Look for pauses (and, with live partials, update them) after this much new
# audio.
PARTIAL_STEP_SECONDS = _env_float("PARTIAL_STEP_SECONDS", 0.4)
# Live audio is split at pauses into short segments, so text for what was
# just said can start as soon as the speaker pauses. With live partials, the
# fast model only re-reads the current segment, keeping each update cheap.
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


# Consultation summary: after a live recording, a local Ollama model turns the
# transcript into a structured English summary. Names differ from the
# discharge summary's OLLAMA_* so the two features are configured separately.
SUMMARY_ENABLED = _env_bool("CLINICAL_SUMMARY_ENABLED", True)
SUMMARY_OLLAMA_HOST = os.environ.get(
    "CLINICAL_SUMMARY_OLLAMA_HOST", "http://localhost:11434"
).rstrip("/")
# About 4B parameters reads mixed Hindi and English far better than the tiny
# models; larger ones are more accurate but slower on a CPU-only server.
SUMMARY_MODEL = get_model("CLINICAL_SUMMARY_MODEL")
# On CPU a summary can take a few minutes, including loading the model.
SUMMARY_TIMEOUT_SECONDS = _env_float("CLINICAL_SUMMARY_TIMEOUT", 300.0)
