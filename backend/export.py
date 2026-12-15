import json
from pathlib import Path

from fastapi import FastAPI
from jsonschema import Draft202012Validator as Validator
from openapi_spec_validator import validate

from app import contracts as c
from app.routes import register
from app.scenario import scenario, uid

root = Path(__file__).resolve().parents[1] / "contracts"


def write(path, data):
    (root / path).write_text(
        json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n"
    )


api = FastAPI(title="RecallShield", version="1.1.0")
register(api, None, True)
spec = api.openapi()
pairs = scenario()
pairs.update(
    {
        "recalls/{id}/activate": (
            c.Decision(reason="Approved demo", reference="synthetic/order"),
            c.RecallCase(
                id=uid(700), alert_id=uid(701), batch_id=uid(100), state="ACTIVE"
            ),
        ),
        "tasks/{id}/evidence": (
            c.Movement(
                key=uid(800),
                source="CONFIRMED",
                destination="QUARANTINED",
                quantity=400,
                unit="pack",
                document_id=uid(400),
                reason="Separated",
                reference="csv/2",
            ),
            c.RecallTask(
                id=uid(500),
                recall_id=uid(700),
                organization_id=uid(4),
                quantity=400,
                state="EVIDENCE_SUBMITTED",
                priority="HIGH",
                kind="QUARANTINE_STOCK",
                due_at="2026-01-01T00:00:00Z",
                potential=False,
            ),
        ),
        "recalls/{id}/reconciliation": (
            None,
            c.ReconciliationSummary(
                unit="pack",
                total=1000,
                confirmed=850,
                potential=100,
                accounted=850,
                verified_withdrawal=0,
                unaccounted=50,
                reconciliation_pct=85,
                withdrawal_pct=0,
                response_pct=33.33,
                evidence_pct=0,
                pending=3,
                overdue=1,
                dispositions=[
                    c.InventoryDisposition(disposition=k, quantity=q, verified=False)
                    for k, q in [
                        ("QUARANTINED", 400),
                        ("CONFIRMED", 450),
                        ("UNACCOUNTED", 50),
                    ]
                ],
            ),
        ),
    }
)
defs = spec["components"]["schemas"]
for p, (a, b) in pairs.items():
    op = spec["paths"][("/internal/v1/" if p in c.internal else "/api/v1/") + p][
        "post" if a else "get"
    ]
    example = {}
    for k, x in [("request", a), ("response", b)]:
        if x is None:
            continue
        data = x.model_dump(mode="json")
        Validator(type(x).model_json_schema()).validate(data)
        example[k] = data
        target = op["requestBody"] if k == "request" else op["responses"]["200"]
        target["content"]["application/json"]["example"] = data
    write("fixtures/" + p.replace("/{id}", "").replace("/", "-") + ".json", example)
validate(spec)
write("openapi.yaml", spec)
bundle = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$defs": json.loads(json.dumps(defs).replace("#/components/schemas/", "#/$defs/")),
}
Validator.check_schema(bundle)
write("schemas/models.json", bundle)
print(len(defs), "schemas", len(spec["paths"]), "paths", len(pairs), "fixtures")
