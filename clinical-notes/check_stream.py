"""Check the live transcription WebSocket and how far its text lags speech.

Streams a 16 kHz mono 16-bit WAV file to /api/transcribe/stream in real
time, the way the browser does, and prints each message with the time it
arrived. "lag" is how long after the audio was sent the final text came.

    python check_stream.py ws://SERVER:8001/api/transcribe/stream recording.wav

Recordings saved by the app (static/recordings/*.wav) are in the right format.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
import wave

import websockets

FRAME_BYTES = 3200  # 100 ms of 16 kHz 16-bit audio, as the browser sends


async def check(url: str, path: str, language: str) -> None:
    with wave.open(path) as wav:
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (16000, 1, 2):
            raise SystemExit("The WAV file must be 16 kHz, mono, 16-bit.")
        pcm = wav.readframes(wav.getnframes())
    duration = len(pcm) / 32000

    async with websockets.connect(url, max_size=None, open_timeout=15) as ws:
        await ws.send(json.dumps({"type": "start", "language": language}))
        start = time.monotonic()

        async def send_audio() -> None:
            for offset in range(0, len(pcm), FRAME_BYTES):
                await ws.send(pcm[offset : offset + FRAME_BYTES])
                await asyncio.sleep(0.1)
            await ws.send(json.dumps({"type": "stop"}))
            print(f"[{time.monotonic() - start:6.1f}s] stop sent ({duration:.1f}s of audio)")

        sender = asyncio.create_task(send_audio())
        async for raw in ws:
            message = json.loads(raw)
            now = time.monotonic() - start
            kind = message["type"]
            text = (message.get("text") or message.get("detail") or "").replace("\n", " ")
            if kind == "partial" and not text:
                continue
            seqs = ""
            if "seq" in message:
                seqs = f" #{message['seq']}"
                if message.get("through", message["seq"]) != message["seq"]:
                    seqs += f"-{message['through']}"
            print(f"[{now:6.1f}s] {kind:8}{seqs} {text[:90]}")
            if kind == "complete":
                print(
                    f"\nDone {now:.1f}s after start, {max(0.0, now - duration):.1f}s "
                    f"after the audio ended. Language: {message.get('language')}"
                )
                break
            if kind == "error":
                break
        sender.cancel()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url", help="ws://host:port/api/transcribe/stream")
    parser.add_argument("wav", help="16 kHz mono 16-bit WAV file")
    parser.add_argument("--language", default="auto", choices=["auto", "en", "hi"])
    args = parser.parse_args()
    asyncio.run(check(args.url, args.wav, args.language))


if __name__ == "__main__":
    main()
