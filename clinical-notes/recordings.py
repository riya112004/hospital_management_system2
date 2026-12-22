from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any
from uuid import uuid4
import wave

from config import (
    RECORDINGS_AUDIO_DIR,
    RECORDINGS_AUDIO_URL,
    RECORDINGS_DIR,
    STREAM_SAMPLE_RATE,
)


def new_recording_id() -> str:
    return uuid4().hex


def recording_paths(recording_id: str, extension: str) -> tuple[Path, Path]:
    """Return the audio path and the metadata path for a recording."""
    RECORDINGS_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
    return (
        RECORDINGS_AUDIO_DIR / f"{recording_id}.{extension}",
        RECORDINGS_DIR / f"{recording_id}.json",
    )


def audio_url(audio_path: Path) -> str:
    """URL at which the existing /static mount serves a saved recording."""
    return f"{RECORDINGS_AUDIO_URL}/{audio_path.name}"


def write_metadata(path: Path, metadata: dict[str, Any]) -> None:
    """Write the metadata atomically so a crash never leaves half a file."""
    partial_path = path.with_suffix(".json.part")
    partial_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(partial_path, path)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_metadata(
    recording_id: str,
    audio_path: Path,
    *,
    content_type: str,
    size_bytes: int,
    requested_language: str,
    status: str,
) -> dict[str, Any]:
    return {
        "recording_id": recording_id,
        "created_at": utc_now(),
        "audio_file": audio_path.name,
        "audio_url": audio_url(audio_path),
        "content_type": content_type,
        "size_bytes": size_bytes,
        "requested_language": requested_language,
        "status": status,
        "language": None,
        "text": None,
    }


def finish_metadata(
    path: Path,
    metadata: dict[str, Any],
    *,
    status: str,
    text: str | None = None,
    language: str | None = None,
    error: str | None = None,
) -> None:
    """Record how a recording ended: completed, failed or interrupted."""
    metadata.update(status=status, completed_at=utc_now())
    if text is not None:
        metadata["text"] = text
    if language is not None:
        metadata["language"] = language
    if error is not None:
        metadata["error"] = error
    write_metadata(path, metadata)


class WavRecorder:
    """Write streamed 16 kHz mono 16-bit PCM straight to a WAV file on disk,
    so a long recording is never held in memory."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.size_bytes = 0
        self._file = wave.open(str(path), "wb")
        self._file.setnchannels(1)
        self._file.setsampwidth(2)
        self._file.setframerate(STREAM_SAMPLE_RATE)

    def write(self, pcm: bytes) -> None:
        self._file.writeframes(pcm)
        self.size_bytes += len(pcm)

    def close(self) -> None:
        self._file.close()
