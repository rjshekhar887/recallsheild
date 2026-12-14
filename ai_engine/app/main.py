import shutil
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, UploadFile

from .core.config import get_settings
from .extraction.document_processing import (
    classify_document,
    extract_text,
    parse_csv_inventory,
    parse_structured_text,
)
from .ingestion.fixture_adapter import load_historical_fixture
from .ocr.tesseract_adapter import TesseractOCR
from .entity_resolution.matcher import resolve_record
from .schemas.models import (
    AlertIngestRequest,
    AlertIngestResponse,
    DocumentExtractResponse,
    EvidenceReference,
    EntityResolveRequest,
    EntityResolveResponse,
    RegulatoryAlert,
)

settings = get_settings()
app = FastAPI(title="RecallShield AI Intelligence Engine", version="0.1.0")
ocr = TesseractOCR()
UPLOAD_DIRECTORY = Path(settings.cache_directory) / "uploads"
UPLOAD_DIRECTORY.mkdir(parents=True, exist_ok=True)


@app.get("/health")
def health():
    return {"status": "ok", "service": "ai-engine", "version": app.version}


@app.get("/ready")
def ready():
    return {
        "status": "ready" if ocr.available else "degraded",
        "ai_provider": settings.ai_provider,
        "ai_available": bool(settings.ai_provider == "mock" or settings.gemini_api_key),
        "ocr_provider": settings.ocr_provider,
        "ocr_available": ocr.available,
        "mock_mode": settings.mock_mode,
        "processing_limits": {"maximum_items": settings.processing_limit},
    }


@app.post("/internal/v1/alerts/ingest", response_model=AlertIngestResponse)
def ingest_alert(request: AlertIngestRequest):
    fixture_id = request.fixture_id or "cdsco_amoxicillin_rx48291"
    try:
        fixture = load_historical_fixture(fixture_id)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    evidence = [
        EvidenceReference(**item)
        for item in fixture.get("evidence", [])
    ]
    alerts = [
        RegulatoryAlert(
            alert_id=alert["alert_id"],
            medicine_name=alert["medicine_name"],
            manufacturer=alert.get("manufacturer"),
            batch_number=alert["batch_number"],
            alert_type=alert["alert_type"],
            severity=alert["severity"],
            source_url=alert.get("source_url"),
            evidence=evidence,
        )
        for alert in fixture["alerts"]
    ]
    return AlertIngestResponse(
        status="completed",
        processing_mode="mock_fixture" if settings.mock_mode else "fixture",
        alerts=alerts,
        source_metadata={
            "fixture_id": fixture_id,
            "source": fixture["source"],
            "published_at": fixture.get("published_at"),
        },
        evidence_references=evidence,
        document_hashes=fixture.get("document_hashes", []),
        parsing_warnings=fixture.get("parsing_warnings", []),
        duplicate_information=[],
    )


@app.post("/internal/v1/documents/extract", response_model=DocumentExtractResponse)
async def extract_document(
    document_type_hint: str | None = None,
    document: UploadFile = File(...),
):
    suffix = Path(document.filename or "document").suffix.lower() or ".txt"
    temporary_path = UPLOAD_DIRECTORY / f"{uuid4().hex}{suffix}"
    with temporary_path.open("wb") as output:
        shutil.copyfileobj(document.file, output)

    try:
        text, source_format, confidence = extract_text(temporary_path, document_type_hint)
        document_type = classify_document(text, document_type_hint)
        if suffix == ".csv":
            fields, line_items, warnings = parse_csv_inventory(temporary_path)
        else:
            fields, line_items, warnings = parse_structured_text(text, document_type)
        evidence = []
        for field, value in fields.items():
            if value is not None:
                evidence.append(EvidenceReference(
                    field=field,
                    source=f"{source_format}:{document.filename}",
                    text=str(value),
                    confidence=confidence,
                ))
        uncertainty = {
            "ocr_confidence": confidence,
            "missing_fields": [key for key, value in fields.items() if value is None],
        }
        return DocumentExtractResponse(
            status="completed",
            processing_mode="local_deterministic",
            document_type=document_type,
            extracted_fields=fields,
            line_items=line_items,
            source_evidence=evidence,
            uncertainty=uncertainty,
            validation_warnings=warnings,
            review_required=bool(warnings or confidence < 0.75),
        )
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    finally:
        temporary_path.unlink(missing_ok=True)


@app.post("/internal/v1/entities/resolve", response_model=EntityResolveResponse)
def resolve_entities(request: EntityResolveRequest):
    results = [
        resolve_record(record.model_dump(exclude_none=False), request.candidate_canonical_products)
        for record in request.extracted_records
    ]
    return EntityResolveResponse(
        status="completed",
        processing_mode="deterministic_resolution",
        results=results,
    )
