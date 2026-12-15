import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


FIXTURES = Path(__file__).parent / "fixtures"
client = TestClient(app)
HEADERS = {"Authorization": "Bearer test-internal-token"}


def fixture(name):
    with (FIXTURES / f"{name}.json").open("r", encoding="utf-8") as handle:
        return json.load(handle)


def test_shared_graph_build_fixture(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    payload = fixture("graph-build")["request"]
    response = client.post("/internal/v1/graph/build", headers=HEADERS, json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"nodes", "edges"}
    assert len(body["nodes"]) == len(payload["organizations"])
    assert len(body["edges"]) == len(payload["transactions"])


def test_shared_trace_fixture(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    payload = fixture("recalls-trace")["request"]
    response = client.post("/internal/v1/recalls/trace", headers=HEADERS, json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"batch_id", "unit", "locations", "unknown"}
    assert body["batch_id"] == payload["batch"]["id"]
    assert body["unit"] == payload["batch"]["unit"]
    assert body["unknown"] == 50
    assert sum(location["quantity"] for location in body["locations"]) == 950
    assert {location["organization_id"]: location["potential"] for location in body["locations"]} == {
        "00000000-0000-0000-0000-000000000004": False,
        "00000000-0000-0000-0000-000000000005": False,
        "00000000-0000-0000-0000-000000000009": False,
    }
    assert sum(location["quantity"] for location in body["locations"]) <= payload["batch"]["total"]


def test_exact_inventory_replay_is_idempotent(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    payload = fixture("recalls-trace")["request"]
    original = client.post("/internal/v1/recalls/trace", headers=HEADERS, json=payload)
    assert original.status_code == 200

    replay_payload = fixture("recalls-trace")["request"]
    replay_payload["inventory"].append(replay_payload["inventory"][0].copy())
    replay = client.post("/internal/v1/recalls/trace", headers=HEADERS, json=replay_payload)
    assert replay.status_code == 200
    assert replay.json() == original.json()
    assert replay.json()["unknown"] == 50
    assert sum(location["quantity"] for location in replay.json()["locations"]) == 950


def test_conflicting_inventory_uuid_is_order_independent(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    payload = fixture("recalls-trace")["request"]
    payload["inventory"].append({
        "id": payload["inventory"][0]["id"],
        "organization_id": payload["inventory"][0]["organization_id"],
        "batch_id": payload["inventory"][0]["batch_id"],
        "quantity": payload["inventory"][0]["quantity"] + 1,
        "unit": payload["inventory"][0]["unit"],
        "reference": payload["inventory"][0]["reference"],
    })
    forward = client.post("/internal/v1/recalls/trace", headers=HEADERS, json=payload)
    payload["inventory"].reverse()
    reverse = client.post("/internal/v1/recalls/trace", headers=HEADERS, json=payload)
    assert forward.status_code == 422
    assert reverse.status_code == 422
    assert forward.json()["detail"]["code"] == "CONFLICTING_INVENTORY_RECORD_UUID"
    assert reverse.json() == forward.json()


def test_distinct_inventory_exceeding_batch_total_is_rejected(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    payload = fixture("recalls-trace")["request"]
    payload["inventory"].append({
        "id": "00000000-0000-0000-0000-000000000999",
        "organization_id": "00000000-0000-0000-0000-000000000006",
        "batch_id": payload["batch"]["id"],
        "quantity": 51,
        "unit": "pack",
        "reference": "synthetic/count/overage",
    })
    response = client.post("/internal/v1/recalls/trace", headers=HEADERS, json=payload)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INVENTORY_TOTAL_EXCEEDS_BATCH"
    assert "exceeding batch total 1000" in response.text


def test_small_reachable_holding_is_confirmed(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    payload = fixture("recalls-trace")["request"]
    payload["inventory"] = [payload["inventory"][1]]
    response = client.post("/internal/v1/recalls/trace", headers=HEADERS, json=payload)
    assert response.status_code == 200
    location = response.json()["locations"][0]
    assert location["quantity"] == 100
    assert location["potential"] is False


def test_genuinely_uncertain_holding_is_potential(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    payload = fixture("recalls-trace")["request"]
    payload["inventory"] = [{
        "id": "00000000-0000-0000-0000-000000000998",
        "organization_id": "00000000-0000-0000-0000-000000000006",
        "batch_id": payload["batch"]["id"],
        "quantity": 25,
        "unit": payload["batch"]["unit"],
        "reference": "synthetic/count/unreachable",
    }]
    response = client.post("/internal/v1/recalls/trace", headers=HEADERS, json=payload)
    assert response.status_code == 200
    assert response.json()["locations"][0]["potential"] is True


def test_unknown_total_and_mixed_units_preserve_uncertainty(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    payload = fixture("recalls-trace")["request"]
    payload["batch"]["total"] = None
    payload["inventory"].append({
        "id": "00000000-0000-0000-0000-000000000997",
        "organization_id": "00000000-0000-0000-0000-000000000006",
        "batch_id": payload["batch"]["id"],
        "quantity": 25,
        "unit": "bottle",
        "reference": "synthetic/count/mixed",
    })
    response = client.post("/internal/v1/recalls/trace", headers=HEADERS, json=payload)
    assert response.status_code == 200
    assert response.json()["unknown"] is None


def test_shared_notification_fixture(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    payload = fixture("notifications-dispatch")["request"]
    response = client.post("/internal/v1/notifications/dispatch", headers=HEADERS, json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"job_id", "status", "reference"}
    assert body["job_id"] == payload["id"]
    assert body["status"] == "SIMULATED"
    replay = client.post("/internal/v1/notifications/dispatch", headers=HEADERS, json=payload)
    assert replay.json() == body


def test_shared_simulation_fixture(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    payload = fixture("simulations-run")["request"]
    response = client.post("/internal/v1/simulations/run", headers=HEADERS, json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"batch", "organizations", "transactions", "inventory", "seed", "unknown"}
    assert body["seed"] == payload["seed"]
    assert body["batch"] == fixture("simulations-run")["response"]["batch"]
    assert body["unknown"] == 50
    replay = client.post("/internal/v1/simulations/run", headers=HEADERS, json=payload)
    assert replay.status_code == 200
    assert replay.json() == body


def test_health_is_public():
    response = client.get("/health")
    assert response.status_code == 200
    assert set(response.json()) == {"status", "mock"}


def test_internal_routes_require_configured_bearer_token(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    payload = fixture("notifications-dispatch")["request"]
    assert client.post("/internal/v1/notifications/dispatch", json=payload).status_code == 401
    assert client.post("/internal/v1/notifications/dispatch", headers={"Authorization": "Bearer wrong"}, json=payload).status_code == 401


def test_duplicate_transactions_and_unknown_destinations(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    payload = fixture("graph-build")["request"]
    payload["transactions"] = payload["transactions"] + [payload["transactions"][0] | {"quantity": 999}]
    payload["transactions"][0]["recipient_id"] = None
    response = client.post("/internal/v1/graph/build", headers=HEADERS, json=payload)
    assert response.status_code == 200
    body = response.json()
    assert len(body["edges"]) == len(payload["transactions"]) - 1


def test_trace_cycle_mixed_units_and_quantity_totals(monkeypatch):
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    payload = fixture("recalls-trace")["request"]
    payload["transactions"].append({
        "id": "00000000-0000-0000-0000-000000000300",
        "sender_id": "00000000-0000-0000-0000-000000000005",
        "recipient_id": "00000000-0000-0000-0000-000000000001",
        "batch_id": payload["batch"]["id"],
        "quantity": 10,
        "unit": "pack",
        "reference": "synthetic/cycle",
    })
    payload["inventory"].append({
        "id": "00000000-0000-0000-0000-000000000301",
        "organization_id": "00000000-0000-0000-0000-000000000006",
        "batch_id": payload["batch"]["id"],
        "quantity": 25,
        "unit": "bottle",
        "reference": "synthetic/mixed-unit",
    })
    response = client.post("/internal/v1/recalls/trace", headers=HEADERS, json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["unknown"] is None
    assert all(location["quantity"] >= 0 for location in body["locations"])
