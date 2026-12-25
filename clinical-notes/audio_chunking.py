"""Split streamed audio into batches at pauses in speech.

Every sample belongs to exactly one batch, and batches end only where the
speaker paused, so combining the batch transcripts in order neither repeats
nor drops words.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from config import (
    BATCH_MAX_SECONDS,
    BATCH_TARGET_SECONDS,
    LONG_PAUSE_SECONDS,
    MIN_PAUSE_SECONDS,
    STREAM_SAMPLE_RATE,
)

SR = STREAM_SAMPLE_RATE
# Silence-only audio is dropped once it is this long, keeping a short margin
# in case the speaker is about to start.
SILENCE_FLUSH_SECONDS = 2.0
# A forced cut never makes a batch shorter than this.
MIN_BATCH_SECONDS = 2.0
# Without a pause, a forced cut looks this far back for the quietest moment.
QUIET_SEARCH_SECONDS = 3.0
FRAME = SR // 50  # 20 ms


@dataclass(frozen=True)
class Cut:
    """Where the next batch ends (in samples) and whether it holds speech."""

    end: int
    has_speech: bool


def pcm16_to_float32(data: bytes) -> np.ndarray:
    """Convert little-endian 16-bit PCM to the float range Whisper expects."""
    usable = len(data) - (len(data) % 2)
    samples = np.frombuffer(data[:usable], dtype="<i2")
    return samples.astype(np.float32) / 32768.0


def find_speech(audio: np.ndarray) -> list[tuple[int, int]]:
    """Speech regions as (start, end) sample offsets, using Silero VAD."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    if len(audio) < FRAME:
        return []
    options = VadOptions(
        min_silence_duration_ms=int(MIN_PAUSE_SECONDS * 1000),
        speech_pad_ms=100,
    )
    return [
        (item["start"], item["end"])
        for item in get_speech_timestamps(audio, options, sampling_rate=SR)
    ]


def _quietest_point(audio: np.ndarray, end: int) -> int:
    """The quietest 20 ms frame shortly before `end`, to avoid cutting a word."""
    start = max(0, end - int(QUIET_SEARCH_SECONDS * SR))
    window = audio[start:end]
    frames = len(window) // FRAME
    if frames == 0:
        return end
    energy = np.square(window[: frames * FRAME].reshape(frames, FRAME)).mean(axis=1)
    return start + int(np.argmin(energy)) * FRAME + FRAME // 2


def choose_cut(
    audio: np.ndarray,
    speech: list[tuple[int, int]],
    *,
    stopping: bool,
) -> Cut | None:
    """Decide whether to close a batch now, and where.

    `audio` is everything not yet in a batch. Batches are kept short so the
    fast model, which re-reads all unbatched audio on every update, stays
    quick. The final lane merges queued batches into one decode, so short
    batches do not raise the accurate model's cost. After a long pause the
    batch closes at once so its text is settled soon after the speaker stops.
    """
    length = len(audio)

    def cut_at(end: int) -> Cut:
        return Cut(end, any(start < end for start, _ in speech))

    if stopping:
        return cut_at(length) if length else None

    if not speech:
        keep = int(MIN_PAUSE_SECONDS * SR)
        if length >= SILENCE_FLUSH_SECONDS * SR:
            return Cut(length - keep, False)
        return None

    # Candidate cut points: the middle of each pause.
    candidates = [
        (end + next_start) // 2
        for (_, end), (next_start, _) in zip(speech, speech[1:])
    ]
    trailing = length - speech[-1][1]
    if trailing >= MIN_PAUSE_SECONDS * SR:
        candidates.append(speech[-1][1] + trailing // 2)

    target = int(BATCH_TARGET_SECONDS * SR)
    limit = int(BATCH_MAX_SECONDS * SR)

    if trailing >= LONG_PAUSE_SECONDS * SR:
        return cut_at(candidates[-1])
    ready = [point for point in candidates if target <= point <= limit]
    if ready:
        return cut_at(max(ready))

    if length >= limit:
        fits = [
            point for point in candidates if MIN_BATCH_SECONDS * SR <= point <= limit
        ]
        return cut_at(max(fits) if fits else _quietest_point(audio, limit))
    return None
