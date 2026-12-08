from pathlib import Path
import tempfile
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from config import ALLOWED_AUDIO_TYPES, CHUNK_SIZE, MAX_AUDIO_BYTES
import transcription


router = APIRouter()


@router.post("/api/transcribe", summary="Transcribe an audio file without saving it")
def transcribe_upload(
    file: Annotated[UploadFile, File(description="Audio to transcribe")],
    language: Annotated[Literal["auto", "en", "hi"], Form()] = "auto",
) -> dict[str, str | None]:
    try:
        content_type = (file.content_type or "").split(";", 1)[0].strip().lower()
        extension = ALLOWED_AUDIO_TYPES.get(content_type)
        if extension is None:
            raise HTTPException(status_code=415, detail="Unsupported audio format")

        with tempfile.TemporaryDirectory(prefix="clinical-transcription-") as directory:
            audio_path = Path(directory) / f"audio.{extension}"
            size_bytes = 0
            with audio_path.open("wb") as output:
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

            selected_language = None if language == "auto" else language
            try:
                text, detected_language = transcription.transcribe_audio_file(
                    audio_path,
                    language=selected_language,
                )
            except OSError as error:
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "The local transcription engine could not be loaded. "
                        "Contact your administrator to allow its native runtime."
                    ),
                ) from error
            return {"text": text, "language": detected_language}
    finally:
        file.file.close()
