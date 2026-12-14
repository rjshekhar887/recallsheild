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
