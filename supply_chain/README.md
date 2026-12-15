# RecallShield Supply Chain Engine

Member 3 implementation for the RecallShield supply-chain service.

## Run locally

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r supply_chain/requirements.txt
INTERNAL_TOKEN=change-me PYTHONPATH=supply_chain .venv/Scripts/python -m uvicorn app.main:app --host 0.0.0.0 --port 8002
```

## Docker

Build from the repository module directory:

```bash
docker build -t recallsheild-supply-chain ./supply_chain
docker run --rm -p 8002:8002 -e INTERNAL_TOKEN=change-me recallsheild-supply-chain
```

`GET /health` and `GET /ready` are public Compose checks. The four internal POST routes require `Authorization: Bearer $INTERNAL_TOKEN`. No real notification delivery is performed.

## Internal endpoints

- `POST /internal/v1/graph/build`
- `POST /internal/v1/recalls/trace`
- `POST /internal/v1/notifications/dispatch`
- `POST /internal/v1/simulations/run`

## Tests

```bash
PYTHONPATH=supply_chain pytest -q supply_chain/tests
```

The tests send the shared graph, trace, notification, and simulation fixtures unchanged and verify response boundaries, replay safety, and bearer-token requirements.
