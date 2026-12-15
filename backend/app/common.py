from . import contracts as c
from . import db as d
from .config import require


def public(model, row):
    return model.model_validate(
        {k: v for k, v in row.items() if k in model.model_fields}
    )


def find(db, t, id, lock=False):
    row = d.get(db, t, id, lock)
    require(row, "Not found", 404)
    return row


def batch(db, id):
    b = find(db, d.batches, id)
    return public(
        c.MedicineBatch,
        dict(b, product=public(c.Product, find(db, d.products, b["product_id"]))),
    )


class Context:
    def __init__(self, db, user, cid):
        self.db = db
        self.user = user
        self.cid = cid
        self.org = user["organization_id"]
        self.staff = user["role"] in ("ADMIN", "REGULATORY_OFFICER")

    def authorize(self, ok):
        require(ok, "Forbidden", 403)

    def scoped(self, row):
        self.authorize(self.staff or row["organization_id"] == self.org)
        return row

    def log(self, action, table, id, body=None, previous=None, current=None, case=None):
        event = d.add(
            self.db,
            d.audit,
            actor_id=self.user["id"],
            organization_id=self.org,
            action=action,
            entity_type=table.name,
            entity_id=id,
            previous=previous,
            current=current,
            correlation_id=self.cid,
            reference=getattr(body, "reference", None),
            reason=getattr(body, "reason", None),
        )
        if case:
            d.add(self.db, d.events, recall_id=case, audit_id=event["id"])

    def enqueue(self, kind, target):
        old = d.rows(
            self.db, d.jobs, d.jobs.c.target_id == target, d.jobs.c.kind == kind
        )
        if old:
            return old[0]
        return d.add(
            self.db,
            d.jobs,
            actor_id=self.user["id"],
            organization_id=self.org,
            correlation_id=self.cid,
            kind=kind,
            target_id=target,
            state="PENDING",
            attempts=0,
        )
