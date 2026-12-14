from app.entity_resolution.matcher import resolve_record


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
