import os
from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as s


def now():
    return datetime.now(UTC)


meta = s.MetaData()


def col(name, t=s.String, nullable=False, **kw):
    return s.Column(name, t, nullable=nullable, **kw)


def fk(name, table, nullable=False):
    return s.Column(
        name, s.Uuid, s.ForeignKey(table + ".id"), nullable=nullable, index=True
    )


def table(name, *cols):
    return s.Table(
        name,
        meta,
        s.Column("id", s.Uuid, primary_key=True, default=uuid4),
        col("created_at", s.DateTime(timezone=True), default=now),
        *cols,
    )


def qty(name="quantity", nullable=False):
    return s.Column(
        name, s.Integer, s.CheckConstraint(f"{name} >= 0"), nullable=nullable
    )


def org():
    return fk("organization_id", "organizations")


def batch():
    return fk("batch_id", "medicine_batches")


def case():
    return fk("recall_id", "recall_cases")


def task():
    return fk("task_id", "recall_tasks")


def ref():
    return col("reference")


def data(name):
    return col(name, s.JSON)


def state():
    return col("state", index=True)


unique = s.UniqueConstraint
orgs = table("organizations", col("name", unique=True), col("kind"))
users = table(
    "users", org(), col("username", unique=True), col("role"), col("password_hash")
)
products = table(
    "products",
    fk("manufacturer_id", "organizations"),
    col("name"),
    col("strength"),
    col("dosage_form"),
    col("packaging"),
    unique("manufacturer_id", "name", "strength", "dosage_form", "packaging"),
)
batches = table(
    "medicine_batches",
    fk("product_id", "products"),
    col("batch_number", index=True),
    col("unit"),
    qty("total", True),
    unique("product_id", "batch_number"),
)
alerts = table(
    "regulatory_alerts",
    col("classification"),
    col("product_name"),
    col("batch_number"),
    fk("batch_id", "medicine_batches", True),
    col("verified", s.Boolean),
    data("resolution"),
)
sources = table(
    "regulatory_evidence",
    fk("alert_id", "regulatory_alerts"),
    col("sha256", unique=True),
    col("source_url"),
    col("published", s.Date, True),
    col("mode"),
    col("excerpt"),
    ref(),
    unique("alert_id"),
)
docs = table(
    "uploaded_documents",
    org(),
    col("sha256"),
    col("media_type"),
    col("content", s.LargeBinary),
    col("status"),
    unique("organization_id", "sha256"),
)
records = table(
    "extracted_records", fk("document_id", "uploaded_documents"), data("fields")
)
transactions = table(
    "distribution_transactions",
    fk("sender_id", "organizations"),
    fk("recipient_id", "organizations", True),
    batch(),
    qty(),
    col("unit"),
    ref(),
    unique("sender_id", "reference", "batch_id"),
)
inventory = table(
    "inventory_records",
    org(),
    batch(),
    qty(),
    col("unit"),
    ref(),
    unique("organization_id", "batch_id"),
)
cases = table(
    "recall_cases",
    batch(),
    fk("alert_id", "regulatory_alerts"),
    state(),
    data("graph"),
    data("trace"),
    unique("batch_id"),
    unique("alert_id"),
)
tasks = table(
    "recall_tasks",
    case(),
    org(),
    state(),
    qty(),
    col("potential", s.Boolean),
    col("due_at", s.DateTime(timezone=True), index=True),
    col("priority"),
    col("kind"),
    unique("recall_id", "organization_id"),
)
balances = table(
    "inventory_dispositions",
    task(),
    col("disposition"),
    qty(),
    col("verified", s.Boolean),
    unique("task_id", "disposition", "verified"),
)
moves = table(
    "inventory_movements",
    task(),
    col("key", s.Uuid, unique=True),
    col("source"),
    col("destination"),
    qty(),
    col("unit"),
    fk("document_id", "uploaded_documents"),
    ref(),
    col("reason"),
    state(),
    data("debits"),
)
notifications = table(
    "notification_records",
    org(),
    task(),
    col("demo", s.Boolean),
    data("result"),
    col("acknowledged_at", s.DateTime(timezone=True), True),
    unique("task_id"),
)
reviews = table(
    "review_cases",
    col("target_id", s.Uuid, unique=True),
    col("kind"),
    col("resolved", s.Boolean),
)
jobs = table(
    "background_jobs",
    org(),
    fk("actor_id", "users"),
    col("kind"),
    col("target_id", s.Uuid),
    state(),
    qty("attempts"),
    col("error", nullable=True),
    col("correlation_id", s.Uuid),
    unique("kind", "target_id"),
)
audit = table(
    "audit_logs",
    fk("actor_id", "users", True),
    fk("organization_id", "organizations", True),
    col("action"),
    col("entity_type"),
    col("entity_id", s.Uuid, True, index=True),
    col("previous", nullable=True),
    col("current", nullable=True),
    col("correlation_id", s.Uuid, index=True),
    col("reference", nullable=True),
    col("reason", nullable=True),
)
events = table(
    "recall_events", case(), fk("audit_id", "audit_logs"), unique("audit_id")
)
engine = s.create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)


def rows(db, t, *filters, lock=False):
    q = s.select(t).where(*filters).order_by(t.c.id)
    return [dict(r) for r in db.execute(q.with_for_update() if lock else q).mappings()]


def get(db, t, id, lock=False):
    return next(iter(rows(db, t, t.c.id == id, lock=lock)), None)


def add(db, t, **values):
    return dict(db.execute(t.insert().values(**values).returning(t)).mappings().one())


def change(db, t, id, **values):
    return dict(
        db.execute(t.update().where(t.c.id == id).values(**values).returning(t))
        .mappings()
        .one()
    )
