# RecallShield Supply Chain Engine

Standalone Member 3 service scaffold. It uses a NetworkX `MultiDiGraph`, deterministic batch-filtered traversal, organization-level movement diagnostics, seeded synthetic fixtures, and mock-only notification dispatch.

## Run

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. uvicorn app.main:app --host 0.0.0.0 --port 8002
```

`GET /health` and `GET /ready` are available. External notification delivery is intentionally disabled; the dispatcher only simulates explicitly approved jobs.

## Important limitations

This is an independently testable initial implementation created because the official repository could not be cloned in the current environment. Its request/response models are provisional module-local models, not approved shared contracts. Backward trace endpoint currently chooses the last supplied organization as its target. The conservation output is a diagnostic, not an authoritative reconciliation. Simulation creates synthetic records only and does not claim comparative performance metrics.
