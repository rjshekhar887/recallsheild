from datetime import date
from typing import Annotated, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import AwareDatetime as Time
from pydantic import BaseModel, ConfigDict, Field

Qty = Annotated[int, Field(strict=True, ge=0)]
Positive = Annotated[int, Field(strict=True, gt=0)]
Text = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
Score = Annotated[float, Field(ge=0, le=1)]
Hash = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
Role = Literal[
    "ADMIN", "REGULATORY_OFFICER", "MANUFACTURER", "DISTRIBUTOR", "PHARMACY", "HOSPITAL"
]
State = Literal[
    "DRAFT", "UNDER_REVIEW", "ACTIVE", "IN_PROGRESS", "AWAITING_VERIFICATION", "CLOSED"
]
TaskState = Literal[
    "PENDING",
    "ACKNOWLEDGED",
    "IN_PROGRESS",
    "EVIDENCE_SUBMITTED",
    "VERIFIED",
    "ESCALATED",
]
Bucket = Literal[
    "CONFIRMED", "QUARANTINED", "RETURNED", "DESTROYED", "SOLD", "OTHER", "UNACCOUNTED"
]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Entity(Model):
    id: UUID


class Organization(Entity):
    name: Text
    kind: Role


class User(Entity):
    username: Text
    organization_id: UUID
    role: Role


class Login(Model):
    username: Text
    password: Annotated[str, Field(min_length=1, max_length=256)]


class Token(Model):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class Product(Entity):
    manufacturer_id: UUID
    name: Text
    strength: Text
    dosage_form: Text
    packaging: Text


class MedicineBatch(Entity):
    product: Product
    batch_number: Text
    unit: Text
    total: Qty | None


class Ingest(Model):
    source_url: Annotated[str, Field(pattern=r"^https://[^\s]+$", max_length=2048)]
    mode: Literal["LIVE", "CACHED", "HISTORICAL", "SYNTHETIC"]


class RegulatoryEvidence(Ingest):
    published: date | None
    excerpt: Text
    sha256: Hash
    reference: Text


class AlertInput(Model):
    classification: Literal["QUALITY_ALERT", "RECALL_INSTRUCTION"]
    product_name: Text
    batch_number: Text
    evidence: RegulatoryEvidence


class RegulatoryAlert(AlertInput, Entity):
    batch_id: UUID | None
    verified: bool


class ExtractedField(Model):
    name: Text
    original: Text
    normalized: Text | None
    confidence: Score
    reference: Text


class ExtractedRecord(Model):
    document_id: UUID
    fields: Annotated[list[ExtractedField], Field(min_length=1)]


class Extract(Model):
    document_id: UUID
    media_type: Literal["image/jpeg", "image/png", "application/pdf", "text/csv"]
    content_base64: str
    sha256: Hash


class Extraction(Model):
    records: Annotated[list[ExtractedRecord], Field(min_length=1)]


class UploadedDocument(Entity):
    organization_id: UUID
    sha256: Hash
    media_type: str
    status: Literal["UPLOADED", "PROCESSING", "REVIEW_REQUIRED", "COMPLETED", "FAILED"]
    records: list[ExtractedRecord]


class Resolve(Model):
    alert: AlertInput
    candidates: list[MedicineBatch]


class EntityResolutionResult(Model):
    batch_id: UUID | None
    confidence: Score
    reference: Text
    ambiguous: bool


class InventoryRecord(Entity):
    organization_id: UUID
    batch_id: UUID
    quantity: Qty
    unit: Text
    reference: Text


class DistributionTransaction(Entity):
    sender_id: UUID
    recipient_id: UUID | None
    batch_id: UUID
    quantity: Positive
    unit: Text
    reference: Text


class SupplyChainNode(Entity):
    name: Text


class SupplyChainEdge(DistributionTransaction):
    pass


class Build(Model):
    batch: MedicineBatch
    organizations: list[Organization]
    transactions: list[DistributionTransaction]
    inventory: list[InventoryRecord]


class Graph(Model):
    nodes: list[SupplyChainNode]
    edges: list[SupplyChainEdge]


class TraceRequest(Build):
    graph: Graph


class Location(Model):
    organization_id: UUID
    quantity: Qty
    potential: bool
    reference: Text


class TraceResult(Model):
    batch_id: UUID
    unit: Text
    locations: list[Location]
    unknown: Qty | None


class NotificationJob(Entity):
    task_id: UUID
    organization_id: UUID
    demo: bool


class NotificationResult(Model):
    job_id: UUID
    status: Literal["SIMULATED", "DELIVERED", "FAILED", "QUEUED"]
    reference: Text


class Notification(NotificationJob):
    result: NotificationResult | None
    acknowledged_at: Time | None


class Simulation(Model):
    seed: int


class SimulationResult(Build):
    seed: int
    unknown: Qty


class Decision(Model):
    reason: Text
    reference: Text


class Review(Decision):
    batch_id: UUID


class Create(Model):
    alert_id: UUID


class RecallCase(Create, Entity):
    batch_id: UUID
    state: State


class RecallTask(Entity):
    recall_id: UUID
    organization_id: UUID
    state: TaskState
    quantity: Qty
    potential: bool
    due_at: Time
    priority: Literal["HIGH", "URGENT"]
    kind: Literal["VERIFY_BATCH_MATCH", "QUARANTINE_STOCK", "INVESTIGATE_DISCREPANCY"]


class Movement(Decision):
    key: UUID
    source: Bucket
    destination: Bucket
    quantity: Positive
    unit: Text
    document_id: UUID


class MovementRecord(Movement, Entity):
    state: Literal["SUBMITTED", "VERIFIED", "REJECTED"]


class EvidenceHistory(Model):
    movements: list[MovementRecord]


class InventoryDisposition(Model):
    disposition: Bucket
    quantity: Qty
    verified: bool


class ReconciliationSummary(Model):
    unit: Text
    total: Qty | None
    confirmed: Qty
    potential: Qty
    accounted: Qty
    verified_withdrawal: Qty
    unaccounted: Qty | None
    reconciliation_pct: float | None
    withdrawal_pct: float | None
    response_pct: float | None
    evidence_pct: float | None
    pending: Qty
    overdue: Qty
    dispositions: list[InventoryDisposition]


class AuditEvent(Entity):
    actor_id: UUID | None
    organization_id: UUID | None
    action: Text
    entity_type: Text
    entity_id: UUID | None
    previous: str | None
    current: str | None
    timestamp: Time
    correlation_id: UUID
    reference: str | None
    reason: str | None


class BackgroundJob(Entity):
    kind: Text
    target_id: UUID
    state: Literal["PENDING", "RUNNING", "FAILED", "DONE"]
    attempts: Qty
    error: str | None


class ReviewCase(Entity):
    target_id: UUID
    kind: Text
    resolved: bool


class Dashboard(Model):
    alerts: Qty
    recalls: Qty
    pending_tasks: Qty
    demo: bool
    mock: bool


class Health(Model):
    status: Literal["ok", "ready"]
    mock: bool


class StandardError(Model):
    code: Text
    message: Text
    correlation_id: UUID


T = TypeVar("T")


class PaginatedResponse(Model, Generic[T]):
    items: list[T]
    total: Qty
    page: Positive
    size: Positive


internal: dict[str, tuple[type[Model], type[Model]]] = {
    "alerts/ingest": (Ingest, AlertInput),
    "documents/extract": (Extract, Extraction),
    "entities/resolve": (Resolve, EntityResolutionResult),
    "graph/build": (Build, Graph),
    "recalls/trace": (TraceRequest, TraceResult),
    "notifications/dispatch": (NotificationJob, NotificationResult),
    "simulations/run": (Simulation, SimulationResult),
}
pages = {
    "alerts": RegulatoryAlert,
    "organizations": Organization,
    "inventory": InventoryRecord,
    "batches": MedicineBatch,
    "recalls": RecallCase,
    "recalls/{id}/tasks": RecallTask,
    "notifications": Notification,
    "audit-logs": AuditEvent,
    "reviews": ReviewCase,
    "tasks": RecallTask,
}
gets = {
    "documents/{id}/content": Extract,
    "alerts/{id}/resolution": EntityResolutionResult,
    "tasks/{id}/history": EvidenceHistory,
    "recalls/{id}/trace": TraceResult,
    "auth/me": User,
    "dashboard/summary": Dashboard,
    "alerts/{id}": RegulatoryAlert,
    "documents/{id}": UploadedDocument,
    "recalls/{id}": RecallCase,
    "recalls/{id}/graph": Graph,
    "recalls/{id}/reconciliation": ReconciliationSummary,
    "jobs/{id}": BackgroundJob,
}
posts = {
    "auth/login": (Login, Token),
    "alerts/ingest": (Ingest, RegulatoryAlert),
    "alerts/{id}/review": (Review, RegulatoryAlert),
    "documents/upload": (None, UploadedDocument),
    "documents/{id}/review": (Decision, UploadedDocument),
    "documents/{id}/retry": (Decision, BackgroundJob),
    "recalls": (Create, RecallCase),
    "demo/run": (Simulation, SimulationResult),
    "jobs/{id}/retry": (Decision, BackgroundJob),
}
for action in ("activate", "review", "trace", "close", "reopen", "submit", "exception"):
    posts["recalls/{id}/" + action] = (
        Decision,
        BackgroundJob if action == "trace" else RecallCase,
    )
for action in ("acknowledge", "verify", "reject", "evidence", "escalate", "confirm"):
    posts["tasks/{id}/" + action] = (
        Movement if action == "evidence" else Decision,
        RecallTask,
    )
