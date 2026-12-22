"""WebSocket endpoint for real-time transcription.

Protocol:

1. The client sends {"type": "start", "language": "auto" | "en" | "hi"}.
2. The client sends binary frames of 16 kHz mono 16-bit little-endian PCM.
   Messages described in stream_session arrive while the user speaks.
3. The client sends {"type": "stop"}. The server finishes the remaining
   batches and replies, like POST /api/transcribe, with
   {"type": "complete", "text", "language", "recording_id", "audio_url"}.

The audio is saved as WAV with its transcript, the same way uploads are.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from stream_session import StreamSession


logger = logging.getLogger(__name__)
router = APIRouter()
LANGUAGES = {"auto", "en", "hi"}


async def _read_start(websocket: WebSocket) -> str | None:
    """Return the requested language, or None if the first message is invalid."""
    try:
        message = json.loads(await websocket.receive_text())
    except (json.JSONDecodeError, TypeError, KeyError):
        return None
    if not isinstance(message, dict) or message.get("type") != "start":
        return None
    language = message.get("language", "auto")
    return language if language in LANGUAGES else None


@router.websocket("/api/transcribe/stream")
async def transcribe_stream(websocket: WebSocket) -> None:
    await websocket.accept()
    send_lock = asyncio.Lock()

    async def send(message: dict[str, Any]) -> None:
        async with send_lock:
            await websocket.send_json(message)

    language = await _read_start(websocket)
    if language is None:
        await send({"type": "error", "detail": "Send a valid start message first."})
        await websocket.close(code=1008)
        return

    session = StreamSession(send, language)
    worker = asyncio.create_task(session.run())
    try:
        while not worker.done():
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                raise WebSocketDisconnect(message.get("code", 1000))
            if message.get("bytes") is not None:
                if not session.add_audio(message["bytes"]):
                    await send(
                        {
                            "type": "error",
                            "detail": "The recording reached its maximum length.",
                        }
                    )
                    break
            elif message.get("text") is not None:
                if json.loads(message["text"]).get("type") == "stop":
                    break
        session.stop()
        result = await worker
        await send({"type": "complete", **result})
        await websocket.close()
    except WebSocketDisconnect:
        # The browser went away: keep what was recorded and transcribed.
        worker.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await worker
        session.finish("interrupted")
    except Exception:
        worker.cancel()
        session.finish("failed")
        logger.exception("Streaming session ended with an error")
        with contextlib.suppress(Exception):
            await websocket.close(code=1011)
