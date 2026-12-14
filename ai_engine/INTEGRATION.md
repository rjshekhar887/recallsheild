# RecallShield AI Engine Integration

## Module overview

The AI engine exposes local, evidence-grounded processing for:

- Historical regulatory alert fixture ingestion.
- PDF, text, CSV, and image document processing.
- Pharmaceutical field and line-item extraction.
- Uncertainty-aware medicine/batch/manifest resolution.
- Health, readiness, and offline status reporting.

The engine does not access or modify a shared database.

## Architecture

- FastAPI service on port `8001`
- Pydantic v2 schemas
- Deterministic fixture and parsing pipeline
- Optional Tesseract OCR adapter
- Optional Gemini HTTP adapter
- RapidFuzz identity matching

## API endpoints

### GET /health

Returns service liveness.

### GET /ready

Reports OCR/AI availability and mock mode.

### POST /internal/v1/alerts/ingest

Request:

```json
{"fixture_id":"cdsco_amoxicillin_rx48291"}
```

### POST /internal/v1/documents/extract

Multipart upload using field name `document`, with optional `document_type_hint`.

### POST /internal/v1/entities/resolve

Request:

```json
{
  "extracted_records":[
    {"medicine_name":"Amoxicillin","manufacturer":"MediCore Pharmaceuticals","batch_number":"RX-48291"}
  ],
  "candidate_canonical_products":[
    {"medicine_name":"Amoxicillin","manufacturer":"MediCore Pharmaceuticals","batch_number":"RX-48291"}
  ]
}
```

## Environment variables

See `ai_engine/.env.example`.

- `AI_PROVIDER`
- `GEMINI_API_KEY`
- `GEMINI_MODEL`
- `OCR_PROVIDER`
- `PROCESSING_LIMIT`
- `REGULATORY_SOURCE_CONFIG`
- `CACHE_DIRECTORY`
- `MOCK_MODE`

## Docker

```powershell
docker build -t recallsheild-ai-engine ./ai_engine
docker run --rm -p 8001:8001 recallsheild-ai-engine
```

## Offline and mock behavior

The checked-in historical fixture at `data/regulatory/cdsco_amoxicillin_rx48291.json`
allows the alert ingestion demonstration without network access. OCR and Gemini
availability are reported through `/ready`. Gemini is not used as a fallback for
deterministic parsing.

## Contract status

No `contracts/openapi.yaml` was present in the repository. Endpoint names and field
names should be validated against the team lead's authoritative contract before merge.

## Actual validation

- Python: 3.13.7
- Tests: 8 passed
- Ruff: all checks passed
- Runtime smoke test:
  - `/health` returned `ok`
  - `/ready` returned `degraded` because Tesseract was not available on the local host
  - Historical fixture ingestion returned batch `RX-48291`
- OCR in this environment requires the Tesseract executable or a Docker image
  containing `tesseract-ocr`.

## Test commands

```powershell
cd ai_engine
python -m pytest -q
python -m ruff check app tests
```
