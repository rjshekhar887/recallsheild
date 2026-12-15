import base64
import json
import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app, settings
from app.schemas.models import (
    AlertIngestResponse,
    DocumentExtractResponse,
    EntityResolveResponse,
)

FIXTURES = Path(__file__).parents[1] / "fixtures"
client = TestClient(app)
TOKEN = "contract-test-token"


@pytest.fixture(autouse=True)
def configure_internal_token(monkeypatch):
    monkeypatch.setattr(settings, "internal_token", TOKEN)


def load_contract_fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"shared-{name}.json").read_text(encoding="utf-8"))


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_reports_auth_and_provider_status():
    response = client.get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert "ocr_available" in body
    assert "ai_available" in body
    assert body["internal_auth_configured"] is True


def test_internal_routes_reject_missing_bearer_token():
    response = client.post(
        "/internal/v1/alerts/ingest",
        json=load_contract_fixture("alerts-ingest")["request"],
    )
    assert response.status_code == 401


def test_internal_routes_reject_invalid_bearer_token():
    response = client.post(
        "/internal/v1/alerts/ingest",
        json=load_contract_fixture("alerts-ingest")["request"],
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert response.status_code == 401


def test_alert_ingest_matches_shared_contract_fixture():
    fixture = load_contract_fixture("alerts-ingest")
    response = client.post(
        "/internal/v1/alerts/ingest",
        json=fixture["request"],
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert response.status_code == 200
    parsed = AlertIngestResponse.model_validate(response.json())
    assert parsed.model_dump(mode="json") == fixture["response"]


def test_document_extract_matches_shared_contract_fixture():
    fixture = load_contract_fixture("documents-extract")
    response = client.post(
        "/internal/v1/documents/extract",
        json=fixture["request"],
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert response.status_code == 200
    parsed = DocumentExtractResponse.model_validate(response.json())
    expected = DocumentExtractResponse.model_validate(fixture["response"])
    assert parsed.records[0].document_id == expected.records[0].document_id
    batch = next(field for field in parsed.records[0].fields if field.name == "batch")
    assert batch.model_dump(mode="json") == expected.records[0].fields[0].model_dump(mode="json")


def test_entity_resolution_matches_shared_contract_fixture():
    fixture = load_contract_fixture("entities-resolve")
    response = client.post(
        "/internal/v1/entities/resolve",
        json=fixture["request"],
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert response.status_code == 200
    parsed = EntityResolveResponse.model_validate(response.json())
    expected = EntityResolveResponse.model_validate(fixture["response"])
    assert parsed == expected


def test_document_extract_rejects_bad_digest():
    fixture = load_contract_fixture("documents-extract")
    fixture["request"]["sha256"] = "0" * 64
    response = client.post(
        "/internal/v1/documents/extract",
        json=fixture["request"],
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert response.status_code == 422


def test_document_extract_rejects_oversized_content(monkeypatch):
    monkeypatch.setattr(settings, "max_document_bytes", 1)
    content = b"batch\nDEMO-0\n"
    response = client.post(
        "/internal/v1/documents/extract",
        json={
            "document_id": "00000000-0000-0000-0000-000000000190",
            "media_type": "text/csv",
            "content_base64": base64.b64encode(content).decode(),
            "sha256": hashlib.sha256(content).hexdigest(),
        },
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert response.status_code == 413


@pytest.mark.parametrize(
    ("content", "expected_detail"),
    [
        (b"batch,quantity\nDEMO-0,40,unexpected\n", "row 2 has 3 cells; expected 2"),
        (b"batch,quantity\nDEMO-0\n", "row 2 has 1 cells; expected 2"),
        (b"batch,batch\nDEMO-0,DEMO-0\n", "Conflicting CSV headers after alias mapping"),
        (b"batch,,quantity\nDEMO-0,x,40\n", "headers must be non-empty"),
        (b'batch,quantity\n"DEMO-0,40\n', "Malformed CSV"),
        (b"batch,quantity\n,\n", "no usable records"),
    ],
)
def test_csv_rejects_structurally_invalid_documents(content, expected_detail):
    response = post_csv(content)
    assert response.status_code == 422
    assert expected_detail in response.json()["detail"]


def test_valid_csv_preserves_backend_document_id_original_values_and_provenance():
    content = b"batch,quantity\n DEMO-0 ,not-a-number\n"

    response = post_csv(content)

    assert response.status_code == 200
    record = response.json()["records"][0]
    assert record["document_id"] == "00000000-0000-0000-0000-000000000190"
    batch = next(field for field in record["fields"] if field["name"] == "batch")
    quantity = next(field for field in record["fields"] if field["name"] == "quantity")
    assert batch["original"] == " DEMO-0 "
    assert batch["normalized"] == "DEMO-0"
    assert batch["reference"] == "csv/2/1"
    assert quantity["original"] == "not-a-number"
    assert quantity["normalized"] is None
    assert quantity["confidence"] == 0
    assert quantity["reference"] == "csv/2/2"


def post_csv(content: bytes):
    request = {
        "document_id": "00000000-0000-0000-0000-000000000190",
        "media_type": "text/csv",
        "content_base64": base64.b64encode(content).decode(),
        "sha256": hashlib.sha256(content).hexdigest(),
    }
    return client.post(
        "/internal/v1/documents/extract",
        json=request,
        headers={"Authorization": f"Bearer {TOKEN}"},
    )


def test_alias_headers_conflict_after_canonical_mapping():
    content = b"batch,batch_number,quantity\nLOT-A,LOT-B,40\n"

    response = post_csv(content)

    assert response.status_code == 422
    assert "Conflicting CSV headers after alias mapping" in response.json()["detail"]
    assert "batch: batch, batch_number" in response.json()["detail"]


def test_medicine_aliases_also_conflict_after_canonical_mapping():
    content = b"medicine,medicine_name\nAmoxicillin,Metformin\n"

    response = post_csv(content)

    assert response.status_code == 422
    assert "Conflicting CSV headers after alias mapping" in response.json()["detail"]
    assert "medicine_name: medicine, medicine_name" in response.json()["detail"]


def test_single_alias_and_original_column_reference_are_preserved():
    content = b'batch_number,quantity\nLOT-A,"40.50"\n'

    response = post_csv(content)

    assert response.status_code == 200
    fields = response.json()["records"][0]["fields"]
    batch = next(field for field in fields if field["name"] == "batch")
    quantity = next(field for field in fields if field["name"] == "quantity")
    assert batch["original"] == "LOT-A"
    assert batch["normalized"] == "LOT-A"
    assert batch["reference"] == "csv/2/1"
    assert quantity["original"] == "40.50"
    assert quantity["normalized"] == "40.50"
    assert quantity["confidence"] == 0.8
    assert quantity["reference"] == "csv/2/2"


def test_large_quantity_is_reviewed_without_decimal_mutation():
    content = b"batch,quantity\nLOT-A,12345678901234567890123456789\n"

    response = post_csv(content)

    assert response.status_code == 200
    quantity = next(
        field
        for field in response.json()["records"][0]["fields"]
        if field["name"] == "quantity"
    )
    assert quantity["original"] == "12345678901234567890123456789"
    assert quantity["normalized"] is None
    assert quantity["confidence"] == 0


def test_delimiter_only_empty_row_checks_width_before_empty_policy():
    content = b"batch,quantity\nLOT-A,2\n,,\n"

    response = post_csv(content)

    assert response.status_code == 422
    assert "row 3 has 3 cells; expected 2" in response.json()["detail"]


def test_valid_row_after_physical_blank_line_is_preserved():
    content = b'batch,quantity\n\nLOT-A,"40"\n'

    response = post_csv(content)

    assert response.status_code == 200
    record = response.json()["records"][0]
    assert record["document_id"] == "00000000-0000-0000-0000-000000000190"
    quantity = next(field for field in record["fields"] if field["name"] == "quantity")
    assert quantity["original"] == "40"
    assert quantity["normalized"] == "40"
    assert quantity["reference"] == "csv/3/2"
