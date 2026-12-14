# RecallShield AI Intelligence Engine

Standalone FastAPI service for regulatory ingestion, OCR-assisted document extraction,
evidence-preserving uncertainty reporting, and pharmaceutical identity resolution.

## Run locally

```powershell
cd ai_engine
py -3.11 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
$env:INTERNAL_TOKEN = "set-the-same-value-as-the-backend"
python -m uvicorn app.main:app --host 0.0.0.0 --port 8001
```

The service runs with deterministic fixture and CSV processing without a Gemini key.
Set `INTERNAL_TOKEN` to the backend's internal token before calling private endpoints.
Tesseract must be installed for image OCR; PDF text extraction uses PyMuPDF.

## Health

- `GET /health`
- `GET /ready`
- `POST /internal/v1/alerts/ingest`
- `POST /internal/v1/documents/extract`
- `POST /internal/v1/entities/resolve`

Private POST requests use the shared JSON contract and require an
`Authorization: Bearer <INTERNAL_TOKEN>` header. Request examples and limitations
are documented in [INTEGRATION.md](INTEGRATION.md).
