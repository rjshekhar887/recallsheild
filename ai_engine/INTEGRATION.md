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

Accepts `source_url` and `mode`. The only currently supported source is the
explicitly synthetic demonstration alert at `https://example.invalid/synthetic`.
Its excerpt digest is verified before returning the shared `AlertInput` shape.
Unknown sources/modes are rejected; there is no arbitrary fixture path selection.

### `POST /internal/v1/documents/extract`

Accepts the shared JSON request with `document_id`, `media_type`, `content_base64`,
and `sha256`. The decoded bytes are size-limited and their SHA-256 digest is checked.
Returns the shared `Extraction` shape with document IDs, extracted fields,
confidence, and source references. CSV quantities are read only from explicit
quantity columns; invoice text quantities require a `Qty`, `Quantity`, or `Stock`
label.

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

The Docker build has not been run in this Windows environment: Docker Desktop was
installed, but its engine requires WSL, which is not installed here.

## Validation status

The contract tests post the actual shared request fixtures and validate all three
responses against the shared response shapes. Current local results:

- `python -m pytest -q`: 15 passed.
- `python -m ruff check app tests`: passed.
- Docker build: not run; Docker Desktop is installed, but its engine requires WSL,
  which is not installed on this machine.

Run the checks with:

```powershell
cd ai_engine
python -m pytest -q
python -m ruff check app tests
```

Docker build verification remains pending until a Docker engine is available.
