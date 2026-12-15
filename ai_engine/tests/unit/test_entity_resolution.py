from app.entity_resolution.matcher import resolve_contract, resolve_record


def test_confirmed_match():
    record = {
        "medicine_name": "Amoxicillin",
        "batch_number": "RX-48291",
        "manufacturer": "MediCore Pharmaceuticals",
    }
    candidate = {
        "medicine_name": "Amoxicillin 500mg",
        "batch_number": "RX-48291",
        "manufacturer": "MediCore Pharmaceuticals",
    }

    result = resolve_record(record, [candidate])

    assert result["match_classification"] == "confirmed"
    assert result["conflicting_fields"] == []
    assert result["uncertainty_score"] < 0.2


def test_different_manufacturer_with_same_batch_is_conflicted():
    record = {
        "medicine_name": "Amoxicillin",
        "batch_number": "RX-48291",
        "manufacturer": "Incorrect Labs",
    }
    candidate = {
        "medicine_name": "Amoxicillin",
        "batch_number": "RX-48291",
        "manufacturer": "MediCore Pharmaceuticals",
    }

    result = resolve_record(record, [candidate])

    assert result["match_classification"] == "no_match"
    assert "manufacturer" in result["conflicting_fields"]
    assert result["review_recommendation"] == "required"


def test_equally_ranked_batches_with_different_strengths_are_ambiguous():
    alert = {
        "product_name": "Synthetic sample 0",
        "batch_number": "DEMO-0",
        "evidence": {"reference": "synthetic/p1"},
    }
    candidates = [
        {
            "id": "00000000-0000-0000-0000-000000000064",
            "batch_number": "DEMO-0",
            "product": {"name": "Synthetic sample 0", "strength": "10 mg"},
        },
        {
            "id": "00000000-0000-0000-0000-000000000065",
            "batch_number": "DEMO-0",
            "product": {"name": "Synthetic sample 0", "strength": "20 mg"},
        },
    ]

    result = resolve_contract(alert, candidates)

    assert result.ambiguous is True
    assert result.batch_id is None
