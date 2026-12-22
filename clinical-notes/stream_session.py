"""One real-time transcription session over a WebSocket.

Audio flows through two lanes:

* The batch lane keeps the audio that is not yet in a batch. About every
  half second it finds speech, closes a batch at a pause when one is due, and
  shows quick provisional text from the fast model.
* The final lane takes closed batches in order and replaces their
  provisional text with accurate text from the main model.

Messages sent to the browser:

  {"type": "pending", "seq": n, "text": ...}  provisional text of batch n
  {"type": "final",   "seq": n, "text": ...}  accurate text of batch n
  {"type": "partial", "text": ...}            words after the last batch
  {"type": "error",   "detail": ...}
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any, Awaitable, Callable

import numpy as np
from starlette.websockets import WebSocketDisconnect

import audio_chunking
from config import (
    MAX_AUDIO_BYTES,
    PARTIAL_STEP_SECONDS,
    PROMPT_CONTEXT_CHARS,
    STREAM_SAMPLE_RATE,
)
import recordings
import transcription


logger = logging.getLogger(__name__)
Send = Callable[[dict[str, Any]], Awaitable[None]]
# Keep one language for the rest of the session once a batch is clearly
# Hindi or clearly English; until then each batch is checked on its own.
LANGUAGE_LOCK_CONFIDENCE = 0.9


class StreamSession:
    def __init__(self, send: Send, requested_language: str) -> None:
        self._send = send
        self.requested_language = requested_language
        self.language = None if requested_language == "auto" else requested_language
        self._last_language = self.language

        self.recording_id = recordings.new_recording_id()
        audio_path, self._metadata_path = recordings.recording_paths(
            self.recording_id, "wav"
        )
        self._recorder = recordings.WavRecorder(audio_path)
        self.metadata = recordings.new_metadata(
            self.recording_id,
            audio_path,
            content_type="audio/wav",
            size_bytes=0,
            requested_language=requested_language,
            status="recording",
        )
        recordings.write_metadata(self._metadata_path, self.metadata)

        self._incoming: list[np.ndarray] = []
        self._unbatched = np.zeros(0, dtype=np.float32)
        self._new_samples = 0
        self._audio_event = asyncio.Event()
        self._stopping = False
        self._batches: asyncio.Queue[tuple[int, np.ndarray, str] | None] = (
            asyncio.Queue()
        )
        self._final_busy = False
        self._next_seq = 0
        self._finals: list[str] = []
        self._closed = False

    # Input from the WebSocket ------------------------------------------------

    def add_audio(self, pcm: bytes) -> bool:
        """Save and queue a PCM frame. Returns False once the size limit is hit."""
        if self._stopping or not pcm:
            return not self._stopping
        if self._recorder.size_bytes + len(pcm) > MAX_AUDIO_BYTES:
            return False
        self._recorder.write(pcm)
        samples = audio_chunking.pcm16_to_float32(pcm)
        self._incoming.append(samples)
        self._new_samples += len(samples)
        self._audio_event.set()
        return True

    def stop(self) -> None:
        self._stopping = True
        self._audio_event.set()

    # Processing ---------------------------------------------------------------

    async def run(self) -> dict[str, Any]:
        """Process audio until stop() and every batch is final."""
        try:
            await asyncio.gather(self._batch_lane(), self._final_lane())
        except (asyncio.CancelledError, WebSocketDisconnect):
            # The browser went away: the WebSocket handler saves the
            # recording as interrupted. This is not a transcription error.
            raise
        except Exception as error:
            logger.exception("Streaming transcription failed")
            self.finish("failed", error=type(error).__name__)
            with contextlib.suppress(Exception):
                await self._send(
                    {
                        "type": "error",
                        "detail": "Transcription failed. The audio was saved.",
                    }
                )
            raise
        text = self.text
        self.finish("completed")
        return {
            "text": text,
            "language": self.language or self._last_language,
            "recording_id": self.recording_id,
            "audio_url": self.metadata["audio_url"],
        }

    @property
    def text(self) -> str:
        return " ".join(part for part in self._finals if part).strip()

    def _final_idle(self) -> bool:
        return not self._final_busy and self._batches.empty()

    def _take_incoming(self) -> None:
        if self._incoming:
            self._unbatched = np.concatenate([self._unbatched, *self._incoming])
            self._incoming.clear()
        self._new_samples = 0

    async def _batch_lane(self) -> None:
        step = int(PARTIAL_STEP_SECONDS * STREAM_SAMPLE_RATE)
        # The latest provisional text and how much unbatched audio it covers.
        last_partial = ""
        partial_covers = 0
        while True:
            await self._audio_event.wait()
            self._audio_event.clear()
            stopping = self._stopping
            if not stopping and self._new_samples < step:
                continue
            self._take_incoming()

            audio = self._unbatched
            speech = await asyncio.to_thread(audio_chunking.find_speech, audio)
            cut = audio_chunking.choose_cut(
                audio, speech, stopping=stopping, final_idle=self._final_idle()
            )
            if cut is not None:
                rest = [(s, e) for s, e in speech if e > cut.end]
                speech_end = max((e for s, e in speech if s < cut.end), default=0)
                # When the batch closes at a pause, the latest provisional text
                # already covers exactly this speech: reuse it instead of
                # transcribing the same audio again.
                reusable = not rest and last_partial and partial_covers >= speech_end
                await self._close_batch(
                    audio[: cut.end],
                    cut.has_speech,
                    provisional=last_partial if reusable else None,
                )
                self._unbatched = audio = audio[cut.end :]
                speech = [(max(0, s - cut.end), e - cut.end) for s, e in rest]
                # The old partial text includes words now shown in the batch:
                # clear it at once, so no word is on screen twice.
                if last_partial:
                    await self._send({"type": "partial", "text": ""})
                last_partial, partial_covers = "", 0

            if stopping:
                await self._batches.put(None)
                await self._send({"type": "partial", "text": ""})
                return

            partial = ""
            if speech:
                partial = await asyncio.to_thread(
                    transcription.transcribe_partial_chunk,
                    audio,
                    language=self.language,
                )
            partial_covers = len(audio)
            if partial != last_partial:
                last_partial = partial
                await self._send({"type": "partial", "text": partial})

    async def _close_batch(
        self, audio: np.ndarray, has_speech: bool, *, provisional: str | None
    ) -> None:
        if not has_speech:
            return  # silence is saved in the recording but not transcribed
        seq = self._next_seq
        self._next_seq += 1
        if provisional is None:
            provisional = await asyncio.to_thread(
                transcription.transcribe_partial_chunk, audio, language=self.language
            )
        await self._send({"type": "pending", "seq": seq, "text": provisional})
        await self._batches.put((seq, audio, provisional))

    async def _final_lane(self) -> None:
        while (item := await self._batches.get()) is not None:
            seq, audio, provisional = item
            self._final_busy = True
            try:
                context = self.text[-PROMPT_CONTEXT_CHARS:]
                text, language, confidence = await asyncio.to_thread(
                    transcription.transcribe_final_chunk,
                    audio,
                    language=self.language,
                    context=context,
                )
            except (RuntimeError, MemoryError):
                # For example the server ran out of memory. Keep the
                # provisional text for this batch and carry on, instead of
                # ending the whole session.
                logger.exception("Final transcription of batch %s failed", seq)
                text, language, confidence = provisional, self._last_language, 0.0
            finally:
                self._final_busy = False
            self._last_language = language
            if (
                self.language is None
                and language is not None
                and confidence >= LANGUAGE_LOCK_CONFIDENCE
            ):
                self.language = language
            self._finals.append(text)
            await self._send({"type": "final", "seq": seq, "text": text})

    # Saving --------------------------------------------------------------------

    def finish(self, status: str, error: str | None = None) -> None:
        """Close the recording and record its outcome. Safe to call twice."""
        if self._closed:
            return
        self._closed = True
        self._recorder.close()
        if self._recorder.size_bytes == 0:
            # Nothing was recorded: keep no empty files.
            self._recorder.path.unlink(missing_ok=True)
            self._metadata_path.unlink(missing_ok=True)
            return
        self.metadata["size_bytes"] = self._recorder.size_bytes
        recordings.finish_metadata(
            self._metadata_path,
            self.metadata,
            status=status,
            text=self.text,
            language=self.language or self._last_language,
            error=error,
        )
