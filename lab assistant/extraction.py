from __future__ import annotations

import io
import os
from dataclasses import dataclass
from statistics import median
from pathlib import Path
from typing import Callable

from PIL import Image, ImageOps

import lab_config

try:
    import fitz
except Exception:
    fitz = None


ProgressCallback = Callable[[int, str], None]
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
SUPPORTED_EXTENSIONS = IMAGE_EXTENSIONS | {".pdf"}


class ExtractionError(RuntimeError):
    pass


@dataclass(frozen=True)
class ExtractionResult:
    text: str
    pages: int
    ocr_used: bool
    engine: str | None = None


@dataclass
class _LayoutRow:
    top: float
    bottom: float
    words: list[tuple[float, float, float, float, str]]


def _layout_rows(
    words: list[tuple[float, float, float, float, str]],
) -> list[list[str]]:
    rows: list[_LayoutRow] = []
    for x0, y0, x1, y1, text in sorted(
        words, key=lambda word: ((word[1] + word[3]) / 2, word[0])
    ):
        if not text.strip():
            continue
        height = max(y1 - y0, 1.0)
        center_y = (y0 + y1) / 2
        candidates: list[tuple[float, _LayoutRow]] = []
        for row in rows:
            row_words = row.words
            row_center = median((word[1] + word[3]) / 2 for word in row_words)
            row_height = median(max(word[3] - word[1], 1.0) for word in row_words)
            overlap = max(0.0, min(y1, row.bottom) - max(y0, row.top))
            if (
                overlap / min(height, row_height) >= 0.35
                or abs(center_y - row_center) <= 0.4 * max(height, row_height)
            ):
                candidates.append((abs(center_y - row_center), row))
        if candidates:
            row = min(candidates, key=lambda candidate: candidate[0])[1]
            row.words.append((x0, y0, x1, y1, text.strip()))
            row.top = min(row.top, y0)
            row.bottom = max(row.bottom, y1)
        else:
            rows.append(_LayoutRow(y0, y1, [(x0, y0, x1, y1, text.strip())]))

    formatted_rows: list[list[str]] = []
    for row in sorted(rows, key=lambda item: item.top):
        row_words = sorted(row.words, key=lambda word: word[0])
        word_heights = [max(word[3] - word[1], 1.0) for word in row_words]
        column_gap = max(2.0, median(word_heights) * 1.5)
        cells: list[list[str]] = []
        cell_right: float | None = None
        for word in row_words:
            x0, x1, text = word[0], word[2], word[4]
            if cell_right is None or x0 - cell_right > column_gap:
                cells.append([text])
            else:
                cells[-1].append(text)
            cell_right = x1
        formatted_rows.append([" ".join(cell) for cell in cells])
    return formatted_rows


def _format_layout_rows(
    words: list[tuple[float, float, float, float, str]],
) -> str:
    return "\n".join("\t".join(row) for row in _layout_rows(words))


def _ocr_with_rapid(image_bytes: bytes) -> tuple[str, str]:
    try:
        from rapidocr_onnxruntime import RapidOCR
    except Exception as error:
        raise ExtractionError("RapidOCR is not installed") from error

    result, _ = RapidOCR()(image_bytes)
    if not result:
        return "", "rapidocr"

    words: list[tuple[float, float, float, float, str]] = []
    for box, text, score in result:
        if float(score) < 0.25 or not str(text).strip():
            continue
        ys = [point[1] for point in box]
        xs = [point[0] for point in box]
        words.append(
            (min(xs), min(ys), max(xs), max(ys), str(text).strip())
        )

    return _format_layout_rows(words).strip(), "rapidocr"


def _ocr_with_pytesseract(image_bytes: bytes) -> tuple[str, str]:
    try:
        import pytesseract
    except Exception as error:
        raise ExtractionError("pytesseract is not installed") from error

    image = Image.open(io.BytesIO(image_bytes))
    command = os.getenv("TESSERACT_CMD")
    if command:
        pytesseract.pytesseract.tesseract_cmd = command
    text = pytesseract.image_to_string(image)
    return text.strip(), "tesseract"


def ocr_image(image_bytes: bytes) -> tuple[str, str]:
    errors: list[str] = []
    engine_names = ("rapidocr", "tesseract")
    engines = {
        "rapidocr": _ocr_with_rapid,
        "tesseract": _ocr_with_pytesseract,
    }

    for name in engine_names:
        try:
            text, engine = engines[name](image_bytes)
            if text:
                return text, engine
            errors.append(
                lab_config.OCR_MESSAGES["empty_result"].format(engine=name)
            )
        except Exception as error:
            errors.append(f"{name}: {error}")

    raise ExtractionError(
        "Could not extract text with OCR. " + " | ".join(errors)
    )


def _prepare_image(image_bytes: bytes) -> bytes:
    with Image.open(io.BytesIO(image_bytes)) as image:
        image.load()
        prepared = ImageOps.exif_transpose(image)
        prepared = ImageOps.grayscale(prepared)
        prepared = ImageOps.autocontrast(prepared)
        if prepared.width < 1800:
            scale = 1800 / prepared.width
            prepared = prepared.resize(
                (1800, max(1, round(prepared.height * scale))),
                Image.Resampling.LANCZOS,
            )
        output = io.BytesIO()
        prepared.save(output, format="PNG")
        return output.getvalue()


def extract_pdf(data: bytes, progress: ProgressCallback) -> ExtractionResult:
    if fitz is not None:
        return _extract_pdf_pymupdf(data, progress)
    return _extract_pdf_pypdf(data, progress)


def _extract_pdf_pypdf(data: bytes, progress: ProgressCallback) -> ExtractionResult:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except Exception as error:
        raise ExtractionError("No PDF text extractor is installed") from error

    try:
        reader = PdfReader(io.BytesIO(data))
        chunks: list[str] = []
        for page_index, page in enumerate(reader.pages, start=1):
            progress(
                int(page_index / max(1, len(reader.pages)) * 100),
                f"Reading page {page_index} of {len(reader.pages)}",
            )
            text = (page.extract_text() or "").strip()
            if text:
                chunks.append(f"\n[Page {page_index}]\n{text}")
            else:
                chunks.append(
                    f"\n[Page {page_index}]\n"
                    "[Scanned page: OCR requires PyMuPDF/page rendering support]"
                )
        if not chunks:
            raise ExtractionError("The PDF contains no readable pages")
    except PdfReadError as error:
        raise ExtractionError(
            "The uploaded PDF is invalid or could not be read"
        ) from error

    return ExtractionResult(
        text="\n".join(chunks).strip(),
        pages=len(reader.pages),
        ocr_used=False,
    )


def _extract_pdf_pymupdf(data: bytes, progress: ProgressCallback) -> ExtractionResult:
    chunks: list[str] = []
    ocr_used = False
    engine: str | None = None

    try:
        with fitz.open(stream=data, filetype="pdf") as document:
            page_count = document.page_count
            for page_index, page in enumerate(document, start=1):
                progress(
                    int(page_index / page_count * 100),
                    f"Reading page {page_index} of {page_count}",
                )
                page_words = page.get_text("words", sort=True)
                native_words = [
                    (float(word[0]), float(word[1]), float(word[2]), float(word[3]), str(word[4]))
                    for word in page_words
                ]
                native_text = (
                    _format_layout_rows(native_words).strip()
                    if native_words
                    else page.get_text("text", sort=True).strip()
                )

                if native_text:
                    chunks.append(
                        f"\n[Page {page_index}]\n"
                        f"{native_text}"
                    )
                    continue

                progress(
                    int(page_index / page_count * 100),
                    f"Running OCR on page {page_index} of {page_count}",
                )
                pixmap = page.get_pixmap(
                    matrix=fitz.Matrix(3, 3),
                    colorspace=fitz.csRGB,
                    alpha=False,
                )
                ocr_text, engine = ocr_image(pixmap.tobytes("png"))
                ocr_used = True
                chunks.append(
                    f"\n[Page {page_index}]\n"
                    f"{ocr_text}"
                )
    except fitz.FileDataError as error:
        raise ExtractionError(
            "The uploaded PDF is invalid or could not be read"
        ) from error

    return ExtractionResult(
        text="\n".join(chunks).strip(),
        pages=page_count,
        ocr_used=ocr_used,
        engine=engine,
    )


def extract_image(data: bytes, progress: ProgressCallback) -> ExtractionResult:
    progress(20, "Preparing image")
    prepared = _prepare_image(data)
    progress(55, "Running OCR")
    text, engine = ocr_image(prepared)
    progress(100, "Extraction complete")
    if not text:
        raise ExtractionError("OCR returned no readable text")
    return ExtractionResult(text=text.strip(), pages=1, ocr_used=True, engine=engine)


def extract_file(
    data: bytes,
    filename: str,
    progress: ProgressCallback | None = None,
) -> ExtractionResult:
    if progress is None:
        progress = lambda *_: None

    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ExtractionError(
            f"Unsupported file type '{extension or 'unknown'}'. Supported: {supported}"
        )
    if not data:
        raise ExtractionError("The uploaded file is empty")

    if extension == ".pdf":
        return extract_pdf(data, progress)
    return extract_image(data, progress)
