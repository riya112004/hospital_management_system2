from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse

from extraction import ExtractionError, extract_file
import lab_config
from report_meta import extract_remarks, parse_patient_context

from report_analyzer.assessment import (
    _create_submission,
    _normalize_patient_sex,
)
from report_analyzer.ai_summary import (
    AIConfigurationError,
    AIInputTooLargeError,
    AISummaryError,
    generate_doctor_summary,
)
from report_analyzer.models import (
    LabResultInput,
)
from report_analyzer.parser import (
    _assign_structured_sections,
    _report_type_from_text,
    parse_cbc_report,
    parse_text_report,
)


__all__ = (
    "ExtractionError",
    "LabResultInput",
    "_create_submission",
    "app",
    "extract_file",
    "lab_config",
    "parse_cbc_report",
    "parse_patient_context",
    "parse_text_report",
)

app = FastAPI(
    title="Lab Report Analyzer",
    description="Upload and analyze a lab report file.",
    openapi_url=None,
    docs_url=None,
    redoc_url=None,
)


MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@app.post("/api/analyze-file", response_class=PlainTextResponse)
async def analyze_uploaded_file(
    file: UploadFile = File(...),
    patient_age_years: int | None = Form(default=None, ge=0, le=130),
    patient_sex: str | None = Form(default=None),
):
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="File is too large. Maximum upload size is 20 MB.",
        )
    try:
        extracted = extract_file(data, file.filename or "upload")
    except ExtractionError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if not extracted.text.strip():
        raise HTTPException(status_code=422, detail="No readable text was found")

    extracted_sex, extracted_age = parse_patient_context(extracted.text)
    upload_sex = patient_sex.strip() if patient_sex and patient_sex.strip() else None
    if upload_sex is not None and _normalize_patient_sex(upload_sex) is None:
        raise HTTPException(
            status_code=422,
            detail=lab_config.ASSESSMENT_NOTES["invalid_patient_sex"],
        )
    patient_sex = (
        _normalize_patient_sex(upload_sex)
        if upload_sex is not None
        else extracted_sex
    )
    patient_age_years = (
        patient_age_years
        if patient_age_years is not None
        else extracted_age
    )
    structured = parse_cbc_report(extracted.text) or parse_text_report(extracted.text)

    structured = structured.model_copy(
        update={
            "report_type": _report_type_from_text(
                extracted.text, structured.results
            )
        }
    )
    structured = _assign_structured_sections(structured, extracted.text)
    lab_remarks = extract_remarks(extracted.text)
    workflow_results = [
        LabResultInput(
            test_name=item.test_name,
            value=item.value,
            unit=item.unit,
            printed_name=item.printed_name,
            printed_value=item.printed_value,
            printed_unit=item.printed_unit,
            unit_unclear=item.unit_unclear,
            unit_note=item.unit_note,
            method=item.method,
            section=item.section,
            reference_range=item.reference_range,
            source_flag=item.flag,
        )
        for item in structured.results
        if item.value is not None
    ]
    report_data = _create_submission(
        patient_age=patient_age_years,
        patient_sex=patient_sex,
        results=workflow_results,
        unclear_values=[item.model_dump() for item in structured.unclear_values],
        no_result_tests=structured.no_result_tests,
    )
    try:
        summary = await generate_doctor_summary(
            extracted_text=extracted.text,
            report_type=structured.report_type,
            patient_age=patient_age_years,
            patient_sex=patient_sex,
            ocr_used=extracted.ocr_used,
            results=report_data["results"],
            unclear_values=report_data["unclear_values"],
            no_result_tests=report_data["no_result_tests"],
            lab_remarks=lab_remarks,
        )
    except AIInputTooLargeError as error:
        raise HTTPException(status_code=413, detail=str(error)) from error
    except AIConfigurationError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except AISummaryError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    return PlainTextResponse(summary)
