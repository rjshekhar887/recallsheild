import base64
import csv
import hashlib
import hmac
import io
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from .core.config import get_settings
from .entity_resolution.matcher import resolve_contract
from .extraction.document_processing import (
    classify_document,
    extract_text,
    parse_structured_text,
)
from .ingestion.fixture_adapter import load_historical_fixture
from .ocr.tesseract_adapter import TesseractOCR
from .schemas.models import (
    AlertIngestRequest,
    AlertIngestResponse,
    DocumentExtractRequest,
    DocumentExtractResponse,
    EntityResolveRequest,
    EntityResolveResponse,
    ExtractedField,
    ExtractedRecord,
)

settings = get_settings()
app = FastAPI(title="RecallShield AI Intelligence Engine", version="0.1.0")
ocr = TesseractOCR()
UPLOAD_DIRECTORY = Path(settings.cache_directory) / "uploads"
UPLOAD_DIRECTORY.mkdir(parents=True, exist_ok=True)

MEDIA_SUFFIXES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "application/pdf": ".pdf",
    "text/csv": ".csv",
}
CSV_FIELD_NAMES = {
    "batch": "batch",
    "batch_number": "batch",
    "product_name": "product_name",
    "medicine_name": "medicine_name",
    "medicine": "medicine_name",
    "manufacturer": "manufacturer",
    "quantity": "quantity",
}


@app.middleware("http")
async def limit_request_size(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            request_size = int(content_length)
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid content length"})
        max_request_bytes = (settings.max_document_bytes * 4 // 3) + 16_384
        if request_size > max_request_bytes:
            return JSONResponse(status_code=413, content={"detail": "Request exceeds size limit"})
    return await call_next(request)


def require_internal_token(authorization: str | None = Header(default=None)):
    if not settings.internal_token:
        raise HTTPException(status_code=503, detail="Internal token is not configured")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Bearer token required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    supplied_token = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(supplied_token, settings.internal_token):
        raise HTTPException(
            status_code=401,
            detail="Invalid bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )


@app.get("/health")
def health():
    return {"status": "ok", "service": "ai-engine", "version": app.version}


@app.get("/ready")
def ready():
    available = ocr.available and bool(settings.internal_token)
    return {
        "status": "ready" if available else "degraded",
        "ai_provider": settings.ai_provider,
        "ai_available": bool(settings.ai_provider == "mock" or settings.gemini_api_key),
        "ocr_provider": settings.ocr_provider,
        "ocr_available": ocr.available,
        "internal_auth_configured": bool(settings.internal_token),
        "mock_mode": settings.mock_mode,
        "processing_limits": {"max_document_bytes": settings.max_document_bytes},
    }


@app.post(
    "/internal/v1/alerts/ingest",
    response_model=AlertIngestResponse,
    dependencies=[Depends(require_internal_token)],
)
def ingest_alert(request: AlertIngestRequest):
    fixture = load_historical_fixture()
    alert = fixture["alert"]
    evidence = alert["evidence"]
    if request.source_url != evidence["source_url"] or request.mode != evidence["mode"]:
        raise HTTPException(status_code=404, detail="No allowlisted regulatory source matches")
    if hashlib.sha256(evidence["excerpt"].encode("utf-8")).hexdigest() != evidence["sha256"]:
        raise HTTPException(status_code=500, detail="Regulatory fixture digest mismatch")
    return alert


def _csv_record_fields(row: dict[str, str | None], row_number: int) -> list[ExtractedField]:
    fields = []
    for column_number, (header, value) in enumerate(row.items(), start=1):
        if not header or value is None or not value.strip():
            continue
        normalized_header = header.strip().lower().replace(" ", "_")
        name = CSV_FIELD_NAMES.get(normalized_header)
        if name is None:
            continue
        original = value.strip()
        normalized = original.upper() if name == "batch" else original
        fields.append(ExtractedField(
            name=name,
            original=original,
            normalized=normalized,
            confidence=0.8,
            reference=f"csv/{row_number}/{column_number}",
        ))
    return fields


@app.post(
    "/internal/v1/documents/extract",
    response_model=DocumentExtractResponse,
    dependencies=[Depends(require_internal_token)],
)
def extract_document(request: DocumentExtractRequest):
    try:
        content = base64.b64decode(request.content_base64, validate=True)
    except (ValueError, base64.binascii.Error) as error:
        raise HTTPException(status_code=422, detail="content_base64 is invalid") from error
    if len(content) > settings.max_document_bytes:
        raise HTTPException(status_code=413, detail="Document exceeds configured size limit")
    digest = hashlib.sha256(content).hexdigest()
    if not hmac.compare_digest(digest, request.sha256):
        raise HTTPException(status_code=422, detail="Document digest mismatch")

    if request.media_type == "text/csv":
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise HTTPException(status_code=422, detail="CSV document must be UTF-8") from error
        records = []
        for row_number, row in enumerate(csv.DictReader(io.StringIO(text)), start=2):
            fields = _csv_record_fields(row, row_number)
            if fields:
                records.append(ExtractedRecord(document_id=request.document_id, fields=fields))
        if not records:
            raise HTTPException(status_code=422, detail="CSV has no extractable records")
        return DocumentExtractResponse(records=records)

    temporary_path = UPLOAD_DIRECTORY / f"{uuid4().hex}{MEDIA_SUFFIXES[request.media_type]}"
    try:
        temporary_path.write_bytes(content)
        text, source_format, confidence = extract_text(temporary_path)
        document_type = classify_document(text)
        fields, _, warnings = parse_structured_text(text, document_type)
        extracted = [
            ExtractedField(
                name=name,
                original=str(value),
                normalized=str(value).strip().upper() if name == "batch_number" else str(value).strip(),
                confidence=confidence,
                reference=f"{source_format}/1",
            )
            for name, value in fields.items()
            if value is not None
        ]
        if not extracted:
            raise HTTPException(status_code=422, detail="Document contained no extractable fields")
        return DocumentExtractResponse(records=[
            ExtractedRecord(document_id=request.document_id, fields=extracted)
        ])
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    finally:
        temporary_path.unlink(missing_ok=True)


@app.post(
    "/internal/v1/entities/resolve",
    response_model=EntityResolveResponse,
    dependencies=[Depends(require_internal_token)],
)
def resolve_entities(request: EntityResolveRequest):
    return resolve_contract(
        request.alert.model_dump(mode="json"),
        [candidate.model_dump(mode="json") for candidate in request.candidates],
    )
