from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ready_reports_provider_status():
    response = client.get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert "ocr_available" in body
    assert "ai_available" in body
    assert "mock_mode" in body


def test_regulatory_ingestion():
    response = client.post(
        "/internal/v1/alerts/ingest",
        json={"fixture_id": "cdsco_amoxicillin_rx48291"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["alerts"][0]["batch_number"] == "RX-48291"


def test_entity_resolution_contract():
    response = client.post(
        "/internal/v1/entities/resolve",
        json={
            "extracted_records": [{
                "medicine_name": "Amoxicillin",
                "batch_number": "RX-48291",
                "manufacturer": "MediCore Pharmaceuticals",
            }],
            "candidate_canonical_products": [{
                "medicine_name": "Amoxicillin",
                "batch_number": "RX-48291",
                "manufacturer": "MediCore Pharmaceuticals",
            }],
        },
    )
    assert response.status_code == 200
    assert response.json()["results"][0]["match_classification"] == "confirmed"
