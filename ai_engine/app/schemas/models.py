from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

SHA256_PATTERN = r"^[0-9a-f]{64}$"


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AlertIngestRequest(ContractModel):
    source_url: str = Field(pattern=r"^https://\S+$", max_length=2048)
    mode: Literal["LIVE", "CACHED", "HISTORICAL", "SYNTHETIC"]


class RegulatoryEvidence(ContractModel):
    source_url: str = Field(pattern=r"^https://\S+$", max_length=2048)
    mode: Literal["LIVE", "CACHED", "HISTORICAL", "SYNTHETIC"]
    published: date | None
    excerpt: str = Field(min_length=1, max_length=1024, pattern=r"\S")
    sha256: str = Field(pattern=SHA256_PATTERN)
    reference: str = Field(min_length=1, max_length=1024, pattern=r"\S")


class AlertPayload(ContractModel):
    classification: Literal["QUALITY_ALERT", "RECALL_INSTRUCTION"]
    product_name: str = Field(min_length=1, max_length=1024, pattern=r"\S")
    batch_number: str = Field(min_length=1, max_length=1024, pattern=r"\S")
    evidence: RegulatoryEvidence


class AlertIngestResponse(AlertPayload):
    pass


class DocumentExtractRequest(ContractModel):
    document_id: UUID
    media_type: Literal["image/jpeg", "image/png", "application/pdf", "text/csv"]
    content_base64: str = Field(max_length=6_990_508)
    sha256: str = Field(pattern=SHA256_PATTERN)


class ExtractedField(ContractModel):
    name: str = Field(min_length=1, max_length=1024, pattern=r"\S")
    original: str = Field(min_length=1, max_length=1024, pattern=r"\S")
    normalized: str | None
    confidence: float = Field(ge=0, le=1)
    reference: str = Field(min_length=1, max_length=1024, pattern=r"\S")


class ExtractedRecord(ContractModel):
    document_id: UUID
    fields: list[ExtractedField] = Field(min_length=1)


class DocumentExtractResponse(ContractModel):
    records: list[ExtractedRecord] = Field(min_length=1)


class CandidateProduct(ContractModel):
    id: UUID
    manufacturer_id: UUID
    name: str = Field(min_length=1, max_length=1024, pattern=r"\S")
    strength: str = Field(min_length=1, max_length=1024, pattern=r"\S")
    dosage_form: str = Field(min_length=1, max_length=1024, pattern=r"\S")
    packaging: str = Field(min_length=1, max_length=1024, pattern=r"\S")


class CandidateBatch(ContractModel):
    id: UUID
    batch_number: str = Field(min_length=1, max_length=1024, pattern=r"\S")
    product: CandidateProduct
    total: int | None = Field(default=None, ge=0)
    unit: str = Field(min_length=1, max_length=1024, pattern=r"\S")


class EntityResolveRequest(ContractModel):
    alert: AlertPayload
    candidates: list[CandidateBatch] = Field(max_length=500)


class EntityResolveResponse(ContractModel):
    batch_id: UUID | None
    confidence: float = Field(ge=0, le=1)
    reference: str
    ambiguous: bool
