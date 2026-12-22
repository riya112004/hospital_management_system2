from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from config import APP_DESCRIPTION, APP_TITLE, STATIC_DIR
from stream_api import router as stream_router
from transcription_api import router


app = FastAPI(title=APP_TITLE, description=APP_DESCRIPTION)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(router)
app.include_router(stream_router)


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
