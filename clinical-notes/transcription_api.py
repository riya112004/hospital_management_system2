import os
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from config import ALLOWED_AUDIO_TYPES, CHUNK_SIZE, MAX_AUDIO_BYTES
import recordings
import transcription


router = APIRouter()


@router.post(
    "/api/transcribe",
    summary="Transcribe an audio file and save the recording with its transcript",
)
def transcribe_upload(
    file: Annotated[UploadFile, File(description="Audio to transcribe")],
    language: Annotated[Literal["auto", "en", "hi"], Form()] = "auto",
) -> dict[str, str | None]:
    try:
        content_type = (file.content_type or "").split(";", 1)[0].strip().lower()
        extension = ALLOWED_AUDIO_TYPES.get(content_type)
        if extension is None:
            raise HTTPException(status_code=415, detail="Unsupported audio format")

        recording_id = recordings.new_recording_id()
        audio_path, metadata_path = recordings.recording_paths(
            recording_id, extension
        )
        partial_path = audio_path.with_name(f"{audio_path.name}.part")

        # Write to a partial file first, so a rejected upload leaves nothing behind.
        size_bytes = 0
        try:
            with partial_path.open("wb") as output:
                while chunk := file.file.read(CHUNK_SIZE):
                    size_bytes += len(chunk)
                    if size_bytes > MAX_AUDIO_BYTES:
                        raise HTTPException(
                            status_code=413,
                            detail="Audio exceeds the 100 MiB upload limit",
                        )
                    output.write(chunk)
            if size_bytes == 0:
                raise HTTPException(status_code=400, detail="Audio file is empty")
        except BaseException:
            partial_path.unlink(missing_ok=True)
            raise
        os.replace(partial_path, audio_path)

        metadata: dict[str, Any] = {
            "recording_id": recording_id,
            "created_at": recordings.utc_now(),
            "audio_file": audio_path.name,
            "audio_url": recordings.audio_url(audio_path),
            "content_type": content_type,
            "size_bytes": size_bytes,
            "requested_language": language,
            "status": "transcribing",
            "language": None,
            "text": None,
        }
        recordings.write_metadata(metadata_path, metadata)

        selected_language = None if language == "auto" else language
        try:
            text, detected_language = transcription.transcribe_audio_file(
                audio_path,
                language=selected_language,
            )
        except Exception as error:
            # Keep the saved audio so the recording is not lost.
            metadata.update(
                status="failed",
                error=type(error).__name__,
                completed_at=recordings.utc_now(),
            )
            recordings.write_metadata(metadata_path, metadata)
            if isinstance(error, OSError):
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "The local transcription engine could not be loaded. "
                        "Contact your administrator to allow its native runtime."
                    ),
                ) from error
            raise

        metadata.update(
            status="completed",
            language=detected_language,
            text=text,
            completed_at=recordings.utc_now(),
        )
        recordings.write_metadata(metadata_path, metadata)
        return {
            "text": text,
            "language": detected_language,
            "recording_id": recording_id,
            "audio_url": metadata["audio_url"],
        }
    finally:
        file.file.close()
