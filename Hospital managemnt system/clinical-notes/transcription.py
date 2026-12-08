from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING

from config import (
    FINAL_BEAM_SIZE,
    HINDI_PROMPT,
    WHISPER_CPU_THREADS,
    WHISPER_MODEL_SIZE,
)

if TYPE_CHECKING:
    from faster_whisper import WhisperModel


_TRANSCRIPTION_LOCK = Lock()


@lru_cache(maxsize=1)
def get_whisper_model() -> WhisperModel:
    from faster_whisper import WhisperModel

    return WhisperModel(
        WHISPER_MODEL_SIZE,
        device="auto",
        compute_type="int8",
        cpu_threads=max(1, WHISPER_CPU_THREADS),
        num_workers=1,
    )


def transcribe_audio_file(
    audio_path: Path,
    *,
    language: str | None = None,
) -> tuple[str, str | None]:
    with _TRANSCRIPTION_LOCK:
        segments, info = get_whisper_model().transcribe(
            str(audio_path),
            language=language,
            vad_filter=True,
            beam_size=FINAL_BEAM_SIZE,
            condition_on_previous_text=False,
            word_timestamps=True,
            hallucination_silence_threshold=2,
            initial_prompt=HINDI_PROMPT if language == "hi" else None,
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()
    return text, info.language
