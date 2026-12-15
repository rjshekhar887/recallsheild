from __future__ import annotations

from enum import Enum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OrganizationKind(str, Enum):
    ADMIN = "ADMIN"
    REGULATORY_OFFICER = "REGULATORY_OFFICER"
    MANUFACTURER = "MANUFACTURER"
    DISTRIBUTOR = "DISTRIBUTOR"
    PHARMACY = "PHARMACY"
    HOSPITAL = "HOSPITAL"


class Organization(StrictModel):
    id: UUID
    kind: OrganizationKind
    name: str = Field(min_length=1, max_length=1024)


class Product(StrictModel):
    id: UUID
    manufacturer_id: UUID
    name: str = Field(min_length=1, max_length=1024)
    strength: str = Field(min_length=1, max_length=1024)
    dosage_form: str = Field(min_length=1, max_length=1024)
    packaging: str = Field(min_length=1, max_length=1024)


class MedicineBatch(StrictModel):
    id: UUID
    product: Product
    batch_number: str = Field(min_length=1, max_length=1024)
    unit: str = Field(min_length=1, max_length=1024)
    total: int | None = Field(default=None, ge=0)


class DistributionTransaction(StrictModel):
    id: UUID
    sender_id: UUID
    recipient_id: UUID | None
    batch_id: UUID
    quantity: int = Field(gt=0)
    unit: str = Field(min_length=1, max_length=1024)
    reference: str = Field(min_length=1, max_length=1024)


class InventoryRecord(StrictModel):
    id: UUID
    organization_id: UUID
    batch_id: UUID
    quantity: int = Field(ge=0)
    unit: str = Field(min_length=1, max_length=1024)
    reference: str = Field(min_length=1, max_length=1024)


class Build(StrictModel):
    batch: MedicineBatch
    organizations: list[Organization]
    transactions: list[DistributionTransaction]
    inventory: list[InventoryRecord]


class SupplyChainNode(StrictModel):
    id: UUID
    name: str = Field(min_length=1, max_length=1024)


class SupplyChainEdge(StrictModel):
    id: UUID
    sender_id: UUID
    recipient_id: UUID | None
    batch_id: UUID
    quantity: int = Field(gt=0)
    unit: str = Field(min_length=1, max_length=1024)
    reference: str = Field(min_length=1, max_length=1024)


class Graph(StrictModel):
    nodes: list[SupplyChainNode]
    edges: list[SupplyChainEdge]


class TraceRequest(StrictModel):
    batch: MedicineBatch
    organizations: list[Organization]
    transactions: list[DistributionTransaction]
    inventory: list[InventoryRecord]
    graph: Graph


class Location(StrictModel):
    organization_id: UUID
    quantity: int = Field(ge=0)
    potential: bool
    reference: str = Field(min_length=1, max_length=1024)


class TraceResult(StrictModel):
    batch_id: UUID
    unit: str
    locations: list[Location]
    unknown: int | None = Field(default=None, ge=0)


class NotificationJob(StrictModel):
    id: UUID
    task_id: UUID
    organization_id: UUID
    demo: bool


class NotificationResult(StrictModel):
    job_id: UUID
    status: Literal["SIMULATED", "DELIVERED", "FAILED", "QUEUED"]
    reference: str = Field(min_length=1, max_length=1024)


class Simulation(StrictModel):
    seed: int


class SimulationResult(StrictModel):
    batch: MedicineBatch
    organizations: list[Organization]
    transactions: list[DistributionTransaction]
    inventory: list[InventoryRecord]
    seed: int
    unknown: int = Field(ge=0)
