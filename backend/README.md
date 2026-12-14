# Core backend
For Compose follow the root README. The standalone service needs Python 3.11 and PostgreSQL 16. Create a local database named rs_demo and configure DATABASE_URL using postgresql+psycopg://USER:PASSWORD@HOST:5432/rs_demo. Export the root .env variables in the API and worker shells. Use random hex values for all secrets.

```sh
cd backend
python3.11 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.seed
uvicorn app.main:app --port 8000
# second shell in backend, same virtual environment and configuration
python -m app.worker
```

The seed command is for demo mode only. To reset a disposable Compose demo stop writes, stop the worker, run the following command and restart the worker. This erases all application data including evidence and audit history in rs_demo.

```sh
docker compose stop worker
docker compose exec -e RESET_DEMO=erase-rs-demo backend python -m app.seed --reset
docker compose start worker
```

## Configuration
| Variable | Meaning |
|---|---|
| DATABASE_URL | Standalone SQLAlchemy URL. Compose derives it from POSTGRES_PASSWORD. |
| POSTGRES_PASSWORD | Random hex password for the local Compose database |
| JWT_SECRET | Random signing secret, at least 32 characters, one-hour token lifetime |
| DEMO_MODE | Explicit true enables synthetic seed and suppresses outbound notifications |
| DEMO_PASSWORD | Local demo accounts only, 12 characters minimum |
| MOCK_SERVICES | Explicit true uses fixtures and requires demo mode |
| AI_URL, SUPPLY_URL | Internal origins on ports 8001 and 8002 |
| INTERNAL_TOKEN | Shared bearer secret for real internal HTTP requests |
| TIMEOUT_SECONDS | HTTPX timeout per operation, default 8 |
| MAX_BYTES | Uploaded file limit, default 5242880, with 8192 bytes of request overhead allowed |
| TASK_HOURS | Default deadline, 24 hours |
| CORS_ORIGIN | Allowed browser origin, default http://localhost:3000 |
| RESET_DEMO | One-time reset confirmation, leave unset otherwise |

## Tests
Use a **disposable** local PostgreSQL database named rs_test. The fixture removes application rows in that database. Set DATABASE_URL to that database at localhost or 127.0.0.1 with demo and mocks enabled. Run from backend.

```sh
alembic upgrade head
alembic check
python export.py
git diff --exit-code ../contracts
ruff check .
ruff format --check .
mypy app
python -m pytest -q
```
