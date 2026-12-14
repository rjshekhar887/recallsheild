from rapidfuzz import fuzz

from ..schemas.models import EvidenceReference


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
        if score >= 0.90 and "manufacturer" not in conflicting and "batch_number" not in conflicting:
            classification = "confirmed"
        elif score >= 0.60:
            classification = "suspected"
        else:
            classification = "no_match"

    evidence = [
        EvidenceReference(
            field=field,
            source="extracted_record",
            text=str(record.get(field)),
        )
        for field in supporting + conflicting
        if record.get(field) is not None
    ]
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
        "evidence_references": evidence,
        "uncertainty_score": uncertainty,
        "review_recommendation": review,
    }
