from typing import Any

from pydantic import BaseModel, Field


class AlertIngestRequest(BaseModel):
    source_config: dict[str, Any] | None = None
    fixture_id: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)


class EvidenceReference(BaseModel):
    field: str
    source: str
    text: str
    location: str | None = None
    confidence: float | None = None


class RegulatoryAlert(BaseModel):
    alert_id: str
    medicine_name: str
    manufacturer: str | None = None
    batch_number: str
    alert_type: str
    severity: str
    source_url: str | None = None
    evidence: list[EvidenceReference] = Field(default_factory=list)


class AlertIngestResponse(BaseModel):
    status: str
    processing_mode: str
    alerts: list[RegulatoryAlert]
    source_metadata: dict[str, Any]
    evidence_references: list[EvidenceReference]
    document_hashes: list[str]
    parsing_warnings: list[str]
    duplicate_information: list[dict[str, Any]]


class DocumentExtractRequest(BaseModel):
    document_reference: str | None = None
    document_type_hint: str | None = None
    processing_config: dict[str, Any] = Field(default_factory=dict)


class DocumentExtractResponse(BaseModel):
    status: str
    processing_mode: str
    document_type: str
    extracted_fields: dict[str, Any]
    line_items: list[dict[str, Any]]
    source_evidence: list[EvidenceReference]
    uncertainty: dict[str, Any]
    validation_warnings: list[str]
    review_required: bool


class ExtractedMedicine(BaseModel):
    medicine_name: str | None = None
    manufacturer: str | None = None
    batch_number: str | None = None
    quantity: int | float | None = None
    quantity_unit: str | None = None


class EntityResolveRequest(BaseModel):
    extracted_records: list[ExtractedMedicine]
    candidate_canonical_products: list[dict[str, Any]] = Field(default_factory=list)
    matching_config: dict[str, Any] = Field(default_factory=dict)


class ResolutionResult(BaseModel):
    input_record: dict[str, Any]
    resolved_product: dict[str, Any] | None = None
    candidate_rankings: list[dict[str, Any]]
    match_classification: str
    supporting_fields: list[str]
    conflicting_fields: list[str]
    evidence_references: list[EvidenceReference]
    uncertainty_score: float
    review_recommendation: str


class EntityResolveResponse(BaseModel):
    status: str
    processing_mode: str
    results: list[ResolutionResult]
