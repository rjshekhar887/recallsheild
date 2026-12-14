from __future__ import annotations
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator

class OrganizationType(StrEnum):
    MANUFACTURER='MANUFACTURER'; DISTRIBUTOR='DISTRIBUTOR'; PHARMACY='PHARMACY'; HOSPITAL='HOSPITAL'; UNKNOWN_DESTINATION='UNKNOWN_DESTINATION'
class TransactionType(StrEnum):
    SHIPMENT='SHIPMENT'; RETURN='RETURN'; CORRECTION='CORRECTION'
class MatchClassification(StrEnum):
    CONFIRMED='CONFIRMED'; SUSPECTED='SUSPECTED'; UNRESOLVED='UNRESOLVED'; EXCLUDED='EXCLUDED'
class AffectedStatus(StrEnum):
    CONFIRMED_AFFECTED='CONFIRMED_AFFECTED'; POTENTIALLY_AFFECTED='POTENTIALLY_AFFECTED'; UNRESOLVED='UNRESOLVED'; NOT_AFFECTED='NOT_AFFECTED'

class Organization(BaseModel):
    model_config=ConfigDict(extra='forbid')
    organization_id: UUID
    name: str = Field(min_length=1, max_length=200)
    organization_type: OrganizationType
    location: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    source_references: list[str] = Field(default_factory=list)

class Transaction(BaseModel):
    model_config=ConfigDict(extra='forbid')
    transaction_id: UUID
    sender_id: UUID
    receiver_id: UUID
    product_id: str = Field(min_length=1)
    batch_id: str | None = None
    original_batch_reference: str | None = None
    manufacturer_id: UUID | None = None
    quantity: int | None = Field(default=None, ge=0)
    quantity_unit: str | None = None
    transaction_type: TransactionType = TransactionType.SHIPMENT
    timestamp: datetime
    invoice_reference: str | None = None
    line_item_reference: str | None = None
    evidence_references: list[str] = Field(default_factory=list)
    match_classification: MatchClassification = MatchClassification.CONFIRMED
    confidence: float | None = Field(default=None, ge=0, le=1)
    supersedes_transaction_id: UUID | None = None
    @field_validator('timestamp')
    @classmethod
    def timestamp_aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None: raise ValueError('timestamp must include timezone')
        return v.astimezone(timezone.utc)

class InventoryRecord(BaseModel):
    model_config=ConfigDict(extra='forbid')
    organization_id: UUID
    product_id: str
    batch_id: str | None = None
    quantity: int | None = Field(default=None, ge=0)
    quantity_unit: str | None = None
    evidence_references: list[str] = Field(default_factory=list)
    match_classification: MatchClassification = MatchClassification.CONFIRMED

class GraphBuildRequest(BaseModel):
    organizations: list[Organization]
    transactions: list[Transaction]
    inventory: list[InventoryRecord] = Field(default_factory=list)
class TraceRequest(BaseModel):
    product_id: str
    batch_id: str
    manufacturer_id: UUID | None = None
    organizations: list[Organization]
    transactions: list[Transaction]
    inventory: list[InventoryRecord] = Field(default_factory=list)
class NotificationJob(BaseModel):
    job_id: UUID
    idempotency_key: str = Field(min_length=1)
    recipient_id: str
    event_type: str
    template: str
    payload: dict[str, Any] = Field(default_factory=dict)
    approved: bool = False
    mode: str = 'mock'
class SimulationRequest(BaseModel):
    random_seed: int = 42
    organization_count: int = Field(default=10, ge=3, le=1000)
    batch_count: int = Field(default=10, ge=1, le=1000)
    transaction_count: int = Field(default=40, ge=1, le=10000)
    missing_record_rate: float = Field(default=.05, ge=0, le=.8)
    duplicate_record_rate: float = Field(default=.03, ge=0, le=.8)
