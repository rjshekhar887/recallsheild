import base64
import csv
import hashlib
import hmac
import io
import re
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
MAX_QUANTITY_INTEGER_DIGITS = 15
MAX_QUANTITY_FRACTION_DIGITS = 6
QUANTITY_PATTERN = re.compile(r"^(?P<integer>\d+)(?:\.(?P<fraction>\d{1,6}))?$")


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
        if value is None or not value.strip():
            continue
        normalized_header = header.strip().lower().replace(" ", "_")
        name = CSV_FIELD_NAMES.get(normalized_header)
        if name is None:
            continue
        original = value
        normalized = original.strip().upper() if name == "batch" else original.strip()
        confidence = 0.8
        if name == "quantity":
            quantity = original.strip()
            match = QUANTITY_PATTERN.fullmatch(quantity)
            if not match:
                normalized = None
                confidence = 0.0
            else:
                integer = match.group("integer")
                fraction = match.group("fraction")
                if len(integer) > MAX_QUANTITY_INTEGER_DIGITS or (
                    fraction is not None
                    and len(fraction) > MAX_QUANTITY_FRACTION_DIGITS
                ):
                    normalized = None
                    confidence = 0.0
                else:
                    normalized = quantity
        fields.append(ExtractedField(
            name=name,
            original=original,
            normalized=normalized,
            confidence=confidence,
            reference=f"csv/{row_number}/{column_number}",
        ))
    return fields


def _extract_csv_records(content: bytes, document_id) -> list[ExtractedRecord]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("CSV document must be UTF-8") from error

    try:
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        try:
            headers = next(reader)
        except StopIteration as error:
            raise ValueError("CSV has no header row") from error

        if not headers or any(not header.strip() for header in headers):
            raise ValueError("CSV headers must be non-empty")
        canonical_headers = [
            CSV_FIELD_NAMES.get(
                header.strip().lower().replace(" ", "_"),
                header.strip().lower().replace(" ", "_"),
            )
            for header in headers
        ]
        conflicts = []
        for canonical in set(canonical_headers):
            original_headers = [
                headers[index]
                for index, mapped in enumerate(canonical_headers)
                if mapped == canonical
            ]
            if len(original_headers) > 1:
                conflicts.append(
                    f"{canonical}: {', '.join(header.strip() or '<empty>' for header in original_headers)}"
                )
        if conflicts:
            raise ValueError(
                "Conflicting CSV headers after alias mapping: " + "; ".join(conflicts)
            )

        records = []
        previous_line = reader.line_num
        while True:
            row_number = previous_line + 1
            try:
                values = next(reader)
            except StopIteration:
                break
            previous_line = reader.line_num

            if not values:
                continue
            if len(values) != len(headers):
                raise ValueError(
                    f"CSV row {row_number} has {len(values)} cells; expected {len(headers)}"
                )
            if not values or all(not value.strip() for value in values):
                continue
            fields = _csv_record_fields(dict(zip(headers, values)), row_number)
            if fields:
                records.append(ExtractedRecord(document_id=document_id, fields=fields))
    except csv.Error as error:
        raise ValueError(f"Malformed CSV: {error}") from error

    if not records:
        raise ValueError("CSV has no usable records")
    return records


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
            records = _extract_csv_records(content, request.document_id)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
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
