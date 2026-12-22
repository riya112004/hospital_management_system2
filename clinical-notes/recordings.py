from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

from config import RECORDINGS_AUDIO_DIR, RECORDINGS_AUDIO_URL, RECORDINGS_DIR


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
