from rapidfuzz import fuzz

from ..schemas.models import EntityResolveResponse


def normalize(value: str | None) -> str:
    if not value:
        return ""
    return "".join(character for character in value.upper() if character.isalnum())


def resolve_record(record: dict, candidates: list[dict]) -> dict:
    input_batch = normalize(record.get("batch_number"))
    input_name = normalize(record.get("medicine_name"))
    input_manufacturer = normalize(record.get("manufacturer"))
    rankings = []

    for candidate in candidates:
        candidate_batch = normalize(candidate.get("batch_number"))
        candidate_name = normalize(candidate.get("medicine_name"))
        candidate_manufacturer = normalize(candidate.get("manufacturer"))

        batch_score = 100 if input_batch and candidate_batch and input_batch == candidate_batch else (
            fuzz.ratio(input_batch, candidate_batch) if input_batch and candidate_batch else 0
        )
        name_score = fuzz.ratio(input_name, candidate_name) if input_name and candidate_name else 0
        manufacturer_score = fuzz.ratio(input_manufacturer, candidate_manufacturer) if input_manufacturer and candidate_manufacturer else 0

        if input_manufacturer and candidate_manufacturer and manufacturer_score < 70:
            score = 0
        else:
            score = round((batch_score * 0.55 + name_score * 0.30 + manufacturer_score * 0.15) / 100, 3)

        rankings.append({
            "candidate": candidate,
            "score": score,
            "batch_similarity": batch_score,
            "name_similarity": name_score,
            "manufacturer_similarity": manufacturer_score,
        })

    rankings.sort(key=lambda item: item["score"], reverse=True)
    top = rankings[0] if rankings else None
    conflicting = []
    supporting = []
    uncertainty = 1.0
    classification = "no_match"

    if top:
        top_batch = normalize(top["candidate"].get("batch_number"))
        top_manufacturer = normalize(top["candidate"].get("manufacturer"))
        if input_batch and top_batch:
            if input_batch == top_batch:
                supporting.append("batch_number")
            else:
                conflicting.append("batch_number")
        if input_name and normalize(top["candidate"].get("medicine_name")):
            candidate_name = normalize(top["candidate"].get("medicine_name"))
            if (
                input_name in candidate_name
                or candidate_name in input_name
                or fuzz.ratio(input_name, candidate_name) >= 85
            ):
                supporting.append("medicine_name")
            else:
                conflicting.append("medicine_name")
        if input_manufacturer and top_manufacturer:
            if fuzz.ratio(input_manufacturer, top_manufacturer) >= 85:
                supporting.append("manufacturer")
            else:
                conflicting.append("manufacturer")

        score = top["score"]
        uncertainty = round(max(0.0, 1.0 - score), 3)
        tied = len(rankings) > 1 and rankings[1]["score"] == score
        if (
            score >= 0.90
            and not tied
            and "manufacturer" not in conflicting
            and "batch_number" not in conflicting
        ):
            classification = "confirmed"
        elif score >= 0.60 or tied:
            classification = "suspected"
        else:
            classification = "no_match"

    review = "none" if classification == "confirmed" else (
        "required" if classification == "suspected" or conflicting else "not_applicable"
    )

    return {
        "input_record": record,
        "resolved_product": top["candidate"] if classification == "confirmed" else None,
        "candidate_rankings": rankings,
        "match_classification": classification,
        "supporting_fields": supporting,
        "conflicting_fields": conflicting,
        "evidence_references": [
            {"field": field, "source": "extracted_record", "text": str(record[field])}
            for field in supporting + conflicting
            if record.get(field) is not None
        ],
        "uncertainty_score": uncertainty,
        "review_recommendation": review,
    }


def resolve_contract(alert: dict, candidates: list[dict]) -> EntityResolveResponse:
    batch_number = normalize(alert["batch_number"])
    product_name = normalize(alert["product_name"])
    scored = []

    for candidate in candidates:
        candidate_batch = normalize(candidate["batch_number"])
        product = candidate["product"]
        candidate_name = normalize(product.get("name"))
        batch_score = 1.0 if batch_number == candidate_batch else 0.0
        name_score = (
            fuzz.ratio(product_name, candidate_name) / 100
            if product_name and candidate_name
            else 0.0
        )
        score = batch_score * 0.8 + name_score * 0.2
        scored.append((score, candidate))

    scored.sort(key=lambda item: item[0], reverse=True)
    reference = alert["evidence"]["reference"]
    if not scored:
        return EntityResolveResponse(
            batch_id=None,
            confidence=0.0,
            reference=reference,
            ambiguous=True,
        )

    best_score, best_candidate = scored[0]
    tied = len(scored) > 1 and scored[1][0] == best_score
    exact_match = (
        best_score == 1.0
        and not tied
        and normalize(best_candidate["batch_number"]) == batch_number
        and normalize(best_candidate["product"].get("name")) == product_name
    )
    return EntityResolveResponse(
        batch_id=best_candidate["id"] if exact_match else None,
        confidence=round(best_score * 0.8, 3),
        reference=reference,
        ambiguous=True,
    )
