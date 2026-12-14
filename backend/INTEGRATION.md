# Member 1 handover
The core API owns authentication, authorization, reviewed alerts and documents, tasks, inventory movements, reconciliation, audit events, simulation preview and durable job execution. See [architecture](../docs/backend/architecture.md) for locking and formulas. This prototype tracks operational decisions. It cannot certify legal recall completion.

## Boot and configuration
Python 3.11, PostgreSQL 16, FastAPI 0.168.0, SQLAlchemy 2.0.59, Alembic 1.20.1, HTTPX 0.29.0 and Pydantic 2.14.4. Use [requirements.txt](requirements.txt) for exact pins. Follow [local setup](README.md) for every variable, installation, database reset and tests. Use alembic upgrade head before starting uvicorn app.main:app and python -m app.worker in separate processes.

For a local synthetic run generate .env as described in the [root guide](../README.md), then run docker compose up --build. Keep DEMO_MODE=true and MOCK_SERVICES=true. To exercise live compute services during a drill set MOCK_SERVICES=false, keep DEMO_MODE=true, share INTERNAL_TOKEN and run docker compose --profile full up --build after peer Dockerfiles arrive. AI_URL and SUPPLY_URL must resolve from the backend network. Only the public API and frontend bind host ports. Real dispatch stays disabled in the drill. Never reuse this demo database or accounts for operational data.

## Interfaces
Use [OpenAPI](../contracts/openapi.yaml) for all routes, schemas, request and response examples. Swagger runs at /docs. GET /health checks process availability. GET /ready checks database schema access and both remote health endpoints when configured. Public prefix /api/v1. Use Authorization Bearer with the token from auth/login. A failed request returns code, message and correlation_id.

| Area | Operations |
|---|---|
| Authentication and dashboard | POST auth/login, GET auth/me and dashboard/summary |
| Data | GET organizations, batches, inventory, alerts, alerts/{id}, alerts/{id}/resolution and reviews. POST alerts/ingest and alerts/{id}/review |
| Documents | POST documents/upload with multipart file. GET documents/{id} and its content. POST review or retry |
| Cases | GET and POST recalls. GET recalls/{id}, graph, trace, reconciliation and tasks. POST review, activate, trace, submit, exception, close or reopen under the case |
| Tasks | GET tasks and tasks/{id}/history. POST acknowledge, confirm, evidence, verify, reject or escalate under tasks/{id} |
| Operations | GET notifications, audit-logs and jobs/{id}. POST jobs/{id}/retry and demo/run |

Internal POST paths under /internal/v1 are alerts/ingest, documents/extract and entities/resolve on AI, then graph/build, recalls/trace, notifications/dispatch and simulations/run on supply. Each request carries X-Correlation-ID and a bearer service token. Examples for each pair are in [fixtures](../contracts/fixtures). Notification retries require downstream deduplication by ID. No approved deviations.

## Demo walkthrough
The seed provides manufacturer1, distributor2 through distributor3, pharmacy4 through pharmacy8, hospital9, hospital10, admin11 and regulatory_officer12. All use the generated local DEMO_PASSWORD. The two synthetic products have ten batches in total. Only DEMO-0 has a linked distribution scenario.

1. On a fresh database run `docker compose exec backend python scripts/demo.py`. The local equivalent is `python scripts/demo.py` from backend with CORE_URL defaulting to http://127.0.0.1:8000. It requires explicit demo and mock flags, signs in as admin11 and exercises the synthetic review and trace workflow. It leaves the case open. For manual replay POST alerts/ingest with {"source_url":"https://example.invalid/synthetic","mode":"SYNTHETIC"}. Inspect resolution, review the suggested batch manually, POST recalls with the returned alert_id and then review, activate and trace. Decisions take {"reason":"Synthetic drill","reference":"synthetic/drill/42"}. Trace returns a job, poll jobs/{id} until DONE. POST demo/run with {"seed":42} previews simulation data without importing it.
2. Inspect reconciliation and task IDs. Expect 850 confirmed, 100 potential, 50 missing and zero verified withdrawals. The manufacturer discrepancy is overdue. The worker simulates notifications. Try submit now and expect HTTP 409.
3. As each assigned user acknowledge the task. For the potential match have staff confirm it after inspection. Upload a separate synthetic CSV with header and one data row for each action. Inspect the extracted fields and source bytes as staff. POST documents/{id}/review. No OCR output updates inventory.
4. As the owner submit evidence using [this movement](../contracts/fixtures/tasks-evidence.json) with the actual document ID, a fresh key, task quantity and source CONFIRMED or UNACCOUNTED for newly found missing packs. Staff inspect history and verify or reject. A return from quarantine uses a second document and source QUARANTINED. Only move missing stock if the drill explicitly simulates finding it.
5. When all quantities are verified, submit and close as authorized staff. Sold or other nonwithdrawn documented units require a regulatory officer exception after submit. Reopen before recording corrections. See tests/test_core.py for the executable sequence.
6. Optional offline history uses the source_url from [historical.json](historical.json) with mode HISTORICAL. The May 2024 CDSCO entry remains separate from the synthetic batch. Its exact publication day is unknown. The evidence digest covers the excerpt, not the entire PDF.

## Verification and limitations
- Python 3.11 and PostgreSQL 16 passed 15 pytest cases, Alembic upgrade and schema comparison, Ruff checks, mypy on app and export validation for 57 schemas, 51 paths and 10 examples. Starlette emitted a TestClient deprecation warning. A local Uvicorn process and independent worker reproduced the four-task demo. GitHub Actions run 49322346926 passed initial core Compose startup, readiness and dependency audit. Check the latest PR run for subsequent changes.
- Service payload tests use simulated HTTP. No live peer end-to-end claim. Real data onboarding, inventory imports, external delivery callbacks, real transactional reconciliation with other systems, role provisioning and patient contact are outside this demo. The simulation endpoint previews results. It does not replace the seeded business state.
- Source matching currently prefilters exact batch numbers. Unmatched records need catalog review. One case per batch and one task per organization are supported. An uncertain total blocks closure. The demo assumes the whole batch is affected. Files are size and format checked, not malware scanned. Use only synthetic, nonconfidential files. Login limiting is per process. No production or clinical assurance.
