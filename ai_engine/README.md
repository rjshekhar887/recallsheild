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
python -m uvicorn app.main:app --host 0.0.0.0 --port 8001
```

The service runs with deterministic fixture and CSV processing without a Gemini key.
Tesseract must be installed for image OCR; PDF text extraction uses PyMuPDF.

## Health

- `GET /health`
- `GET /ready`
- `POST /internal/v1/alerts/ingest`
- `POST /internal/v1/documents/extract`
- `POST /internal/v1/entities/resolve`
