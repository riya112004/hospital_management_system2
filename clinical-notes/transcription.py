from __future__ import annotations

import logging
from pathlib import Path
from threading import Lock, Thread
from typing import TYPE_CHECKING, Any, Callable, TypeVar

import numpy as np

from config import (
    AUTO_LANGUAGE,
    ENGLISH_SHARE_THRESHOLD,
    FINAL_BEAM_SIZE,
    HINDI_PROMPT,
    LIVE_PARTIALS,
    MAX_TOKENS_PER_SECOND,
    MODEL_DIR,
    PARTIAL_CPU_THREADS,
    PARTIAL_MODEL_SIZE,
    STREAM_CPU_THREADS,
    STREAM_FINAL_BEAM_SIZE,
    STREAM_MODEL,
    UPLOAD_BATCH_SIZE,
    WHISPER_CPU_THREADS,
    WHISPER_MODEL_SIZE,
)
from text_cleanup import collapse_repeats

if TYPE_CHECKING:
    from faster_whisper import BatchedInferencePipeline, WhisperModel


logger = logging.getLogger(__name__)
T = TypeVar("T")
SAMPLE_RATE = 16000
WINDOW_SECONDS = 30
# Whisper's limit for prompt and generated tokens together.
MAX_WHISPER_TOKENS = 448

# One lock per model: different models can run side by side, but each model
# decodes one request at a time to keep CPU use predictable.
_FINAL_LOCK = Lock()
_STREAM_LOCK = Lock()
_PARTIAL_LOCK = Lock()
# Streaming with the upload model shares that model's instance and lock.
_STREAM_IS_FINAL = STREAM_MODEL == WHISPER_MODEL_SIZE
_LOAD_LOCK = Lock()
_models: dict[str, Any] = {}


def _load_once(key: str, factory: Callable[[], T]) -> T:
    """Create a model once, even when several requests ask for it together."""
    if key not in _models:
        with _LOAD_LOCK:
            if key not in _models:
                _models[key] = factory()
    return _models[key]


def get_whisper_model() -> WhisperModel:
    """The accurate model, used for uploads and final streaming text."""

    def create() -> WhisperModel:
        from faster_whisper import WhisperModel

        return WhisperModel(
            WHISPER_MODEL_SIZE,
            device="auto",
            compute_type="int8",
            cpu_threads=max(1, WHISPER_CPU_THREADS),
            num_workers=1,
            download_root=str(MODEL_DIR),
        )

    return _load_once("final", create)


def get_stream_model() -> WhisperModel:
    """The model that writes live-stream text."""
    if _STREAM_IS_FINAL:
        return get_whisper_model()

    def create() -> WhisperModel:
        from faster_whisper import WhisperModel

        return WhisperModel(
            STREAM_MODEL,
            device="auto",
            compute_type="int8",
            cpu_threads=max(1, STREAM_CPU_THREADS),
            num_workers=1,
            download_root=str(MODEL_DIR),
        )

    return _load_once("stream", create)


def _stream_lock() -> Lock:
    return _FINAL_LOCK if _STREAM_IS_FINAL else _STREAM_LOCK


def get_batched_pipeline() -> BatchedInferencePipeline:
    def create() -> BatchedInferencePipeline:
        from faster_whisper import BatchedInferencePipeline

        return BatchedInferencePipeline(get_whisper_model())

    return _load_once("batched", create)


def get_partial_model() -> WhisperModel:
    """The fast model, used for provisional words while the user speaks."""

    def create() -> WhisperModel:
        from faster_whisper import WhisperModel

        return WhisperModel(
            PARTIAL_MODEL_SIZE,
            device="auto",
            compute_type="int8",
            cpu_threads=max(1, PARTIAL_CPU_THREADS),
            num_workers=1,
            download_root=str(MODEL_DIR),
        )

    return _load_once("partial", create)


def preload_models() -> None:
    """Load the models and run each once, so the first user does not wait.

    The streaming models load first: a live session should not wait for the
    much larger upload model.
    """
    try:
        silence = np.zeros(16000, dtype=np.float32)
        # The voice activity model used to split live audio into batches.
        from audio_chunking import find_speech

        find_speech(silence)
        models = [(get_stream_model, _stream_lock())]
        if LIVE_PARTIALS:
            models.append((get_partial_model, _PARTIAL_LOCK))
        if not _STREAM_IS_FINAL:
            models.append((get_whisper_model, _FINAL_LOCK))
        for load, lock in models:
            model = load()
            with lock:
                segments, _ = model.transcribe(
                    silence, language="en", beam_size=1, without_timestamps=True
                )
                list(segments)
        get_batched_pipeline()
        logger.info("Transcription models are loaded")
    except Exception:
        # A failed preload is not fatal: requests load the models on demand
        # and report the error to the user.
        logger.exception("Could not preload transcription models")


def start_preloading() -> Thread:
    thread = Thread(target=preload_models, name="whisper-preload", daemon=True)
    thread.start()
    return thread


def _prompt(language: str, context: str = "") -> str | None:
    parts = [HINDI_PROMPT if language == "hi" else "", context.strip()]
    prompt = " ".join(part for part in parts if part)
    return prompt or None


def _decode_options(
    model: WhisperModel, seconds: float, language: str, context: str = ""
) -> dict[str, Any]:
    """Options shared by every decode.

    * One temperature only. Whisper's default retries at higher temperatures
      sample random tokens, which is where invented Hindi words came from.
    * A token limit proportional to the audio length, so a repetition loop
      stops early instead of running to the model's maximum. Prompt and output
      share Whisper's 448-token limit, so the prompt's length is subtracted.
    """
    prompt = _prompt(language, context)
    prompt_tokens = 0
    if prompt:
        # Whisper keeps at most the last 223 prompt tokens.
        prompt_tokens = min(223, len(model.hf_tokenizer.encode(" " + prompt).ids))
    # Start-of-transcript, language, task, previous-text and timestamp markers.
    room = MAX_WHISPER_TOKENS - prompt_tokens - 6
    wanted = int(MAX_TOKENS_PER_SECOND * min(seconds, WINDOW_SECONDS)) + 16
    return {
        "language": language,
        "temperature": 0.0,
        "max_new_tokens": max(16, min(wanted, room)),
        "condition_on_previous_text": False,
        "initial_prompt": prompt,
    }


def _join(segments) -> str:
    text = " ".join(segment.text.strip() for segment in segments).strip()
    return collapse_repeats(text)


def choose_language(model: WhisperModel, audio: np.ndarray) -> tuple[str, float]:
    """Pick Hindi or English for speech, and how sure the choice is (0.5-1).

    Only Hindi and English are allowed: decoding Hindi speech as English
    makes Whisper translate it, which produced unrelated English sentences.
    Urdu sounds the same as spoken Hindi, so it counts as Hindi.
    """
    _, _, probabilities = model.detect_language(audio[: WINDOW_SECONDS * SAMPLE_RATE])
    found = dict(probabilities)
    hindi = found.get("hi", 0.0) + found.get("ur", 0.0)
    english = found.get("en", 0.0)
    share = english / max(hindi + english, 1e-9)
    if share >= ENGLISH_SHARE_THRESHOLD:
        return "en", share
    return "hi", 1.0 - share


def resolve_language(
    model: WhisperModel, audio: np.ndarray, language: str | None
) -> tuple[str, float]:
    """The language to decode as, and how sure that choice is.

    `language` None means "auto": decoded as AUTO_LANGUAGE (mixed Hindi and
    English by default), or detected when AUTO_LANGUAGE is "detect".
    """
    if language is not None:
        return language, 1.0
    if AUTO_LANGUAGE == "detect":
        return choose_language(model, audio)
    return AUTO_LANGUAGE, 1.0


def transcribe_audio_file(
    audio_path: Path,
    *,
    language: str | None = None,
) -> tuple[str, str]:
    """Transcribe a whole uploaded file.

    The batched pipeline splits the audio at pauses and decodes the pieces
    in batches, which is faster than one long sequential pass.
    """
    from faster_whisper import decode_audio

    audio = decode_audio(str(audio_path), sampling_rate=SAMPLE_RATE)
    with _FINAL_LOCK:
        if language is None:
            language, _ = resolve_language(get_whisper_model(), audio, language)
        segments, _ = get_batched_pipeline().transcribe(
            audio,
            vad_filter=True,
            beam_size=FINAL_BEAM_SIZE,
            batch_size=UPLOAD_BATCH_SIZE,
            **_decode_options(get_whisper_model(), WINDOW_SECONDS, language),
        )
        text = _join(segments)
    return text, language


def transcribe_final_chunk(
    audio: np.ndarray,
    *,
    language: str | None,
    context: str = "",
) -> tuple[str, str, float]:
    """Accurate text for streamed audio, its language and how sure that
    choice is.

    `context` is the end of the text already finalized, so terms and
    spelling stay consistent from one batch to the next.
    """
    with _stream_lock():
        model = get_stream_model()
        language, confidence = resolve_language(model, audio, language)
        segments, _ = model.transcribe(
            audio,
            vad_filter=True,
            beam_size=STREAM_FINAL_BEAM_SIZE,
            **_decode_options(model, len(audio) / SAMPLE_RATE, language, context),
        )
        text = _join(segments)
    return text, language, confidence


def transcribe_partial_chunk(audio: np.ndarray, *, language: str | None) -> str:
    """Quick provisional text. The caller only passes audio with speech."""
    with _PARTIAL_LOCK:
        model = get_partial_model()
        language, _ = resolve_language(model, audio, language)
        segments, _ = model.transcribe(
            audio,
            beam_size=1,
            vad_filter=False,
            without_timestamps=True,
            **_decode_options(model, len(audio) / SAMPLE_RATE, language),
        )
        return _join(segments)
