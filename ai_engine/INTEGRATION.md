# RecallShield AI Engine Integration

## Module overview

The AI Engine is a private FastAPI service on port `8001`. It performs deterministic
regulatory fixture ingestion, bounded document extraction, and uncertainty-aware
batch resolution. It does not access the shared database.

## Shared internal API

All `/internal/v1/*` endpoints require `Authorization: Bearer $INTERNAL_TOKEN`.
Request and response payloads follow the shared v1 contracts from the backend
feature branch. The current `develop` branch does not yet include those contracts;
the shared fixtures are vendored under `tests/fixtures/shared-*.json` for contract
tests.

### `GET /health` and `GET /ready`

Health reports liveness. Readiness reports OCR and internal-token configuration.

### `POST /internal/v1/alerts/ingest`

Accepts `{"source_url":"https://example.invalid/synthetic","mode":"SYNTHETIC"}`.
That exact allowlisted source/mode pair is the only supported ingestion request.
It returns one explicitly synthetic `QUALITY_ALERT`-classified sample, verifies
the supporting excerpt's SHA-256 digest, and labels the evidence as `SYNTHETIC`.
It does not ingest CDSCO or other government feeds, and it does not represent a
formal recall order. Other source URLs or modes return HTTP 404; callers cannot
select arbitrary fixture paths.

### `POST /internal/v1/documents/extract`

Accepts the shared JSON request with `document_id`, `media_type`, `content_base64`,
and `sha256`. The decoded bytes are size-limited and their SHA-256 digest is checked.
Returns the shared `Extraction` shape with document IDs, extracted fields,
confidence, and source references. CSV quantities are read only from explicit
quantity columns. CSV headers must be non-empty and unique; each nonblank row
must have exactly the header width and valid CSV quoting. Invalid structure and
files with no usable records return HTTP 422. Original cell text and 1-based
row/column references are retained. Unparseable quantities have a null normalized
value and zero confidence for review; quantities are never inferred from batch
identifiers or medicine strengths.
Supported quantity text is unsigned fixed-point decimal notation with 1-15
integer digits and 0-6 fractional digits. Exponents, negatives, more than 15
integer digits, more than 6 fractional digits, and malformed numeric text are
marked for review with `normalized: null` and confidence `0`. Supported examples
include `40`, `40.50`, and values within the fixed-point bounds.

### `POST /internal/v1/entities/resolve`

Accepts the shared `alert` and bounded `candidates` fields, and returns
`batch_id`, `confidence`, `reference`, and `ambiguous`. Equal-ranked candidates
are kept ambiguous and do not receive a selected batch ID. Results are marked for
review because the current contract does not provide strength in the alert.

## Configuration and limits

See `.env.example`.

- `INTERNAL_TOKEN`: must match the backend `INTERNAL_TOKEN`.
- `MAX_DOCUMENT_BYTES`: decoded upload limit; default 5 MiB.
- `AI_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`: optional AI provider settings.
- `OCR_PROVIDER`: local Tesseract adapter setting.
- `CACHE_DIRECTORY`: temporary document storage.
- `MOCK_MODE`: reports fixture/demo operation; it does not silently replace live AI.

## Synthetic regulatory data

`data/regulatory/synthetic_alert.json` is a clearly marked fabricated demonstration
record, not a CDSCO or government notice. The supporting document is included under
`data/regulatory/source_documents/`; its excerpt SHA-256 is checked at ingestion.
Both files are inside the Docker build context.

## Run and build

```powershell
cd ai_engine
python -m pip install -r requirements.txt
$env:INTERNAL_TOKEN = "set-the-same-value-as-the-backend"
python -m uvicorn app.main:app --host 0.0.0.0 --port 8001
```

```powershell
docker build -t recallsheild-ai-engine ./ai_engine
docker run --rm -p 8001:8001 -e INTERNAL_TOKEN="your-local-token" recallsheild-ai-engine
```

## Validation status

The contract tests post the actual shared request fixtures and validate all three
responses against the shared response shapes. Current local results:

- `python -m pytest -q`: 29 passed.
- `python -m ruff check app tests`: passed.
- Docker image `recallsheild-ai-engine:verification` built successfully.
- Container smoke test: `/health` returned `ok`; `/ready` returned `ready` with OCR
  available; `alerts/ingest`, `documents/extract`, and `entities/resolve` each
  returned HTTP 200 for their shared fixtures; an unsupported source returned 404.
- Smoke-test container was removed after verification.

Run the checks with:

```powershell
cd ai_engine
python -m pytest -q
python -m ruff check app tests
```
