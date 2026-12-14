import base64
import logging
import time
from datetime import timedelta

from . import client
from . import config as cfg
from . import contracts as c
from . import db as d
from .common import Context, batch, find, public
from .config import require
from .ledger import act, adjust


def trace(ctx, id):
    db = ctx.db
    case = find(db, d.cases, id, True)
    require(case["state"] == "ACTIVE")
    b = batch(db, case["batch_id"])
    build = c.Build(
        batch=b,
        organizations=[
            public(c.Organization, r)
            for r in d.rows(db, d.orgs)
            if r["kind"] not in ("ADMIN", "REGULATORY_OFFICER")
        ],
        transactions=[
            public(c.DistributionTransaction, r)
            for r in d.rows(db, d.transactions, d.transactions.c.batch_id == b.id)
        ],
        inventory=[
            public(c.InventoryRecord, r)
            for r in d.rows(db, d.inventory, d.inventory.c.batch_id == b.id)
        ],
    )
    require(all(r.unit == b.unit for r in build.inventory + build.transactions))
    graph = client.call("graph/build", build, ctx.cid)
    ids = {o.id for o in build.organizations}
    require({n.id for n in graph.nodes} == ids and len(graph.nodes) == len(ids))
    require(
        [dict(e) for e in sorted(graph.edges, key=lambda e: e.id)]
        == [dict(e) for e in build.transactions]
    )
    result = client.call(
        "recalls/trace", c.TraceRequest(**dict(build), graph=graph), ctx.cid
    )
    require(result.batch_id == b.id and result.unit == b.unit)
    total = sum(location.quantity for location in result.locations)
    require(
        b.total is None
        or total <= b.total
        and (result.unknown is None or result.unknown + total == b.total)
    )
    seen = set()
    counts = {i.organization_id: i.quantity for i in build.inventory}
    for location in result.locations:
        require(location.organization_id in ids - seen and location.quantity > 0)
        require(
            location.potential
            or counts.get(location.organization_id) == location.quantity,
            "Unsupported confirmed location",
        )
        seen.add(location.organization_id)
    require(set(counts) <= seen)
    pending = [
        (location.organization_id, location.quantity, location.potential, "CONFIRMED")
        for location in result.locations
    ]
    gap = b.total - total if b.total is not None else result.unknown
    if gap:
        require(
            b.product.manufacturer_id not in seen,
            "Separate discrepancy assignment required",
        )
        pending.append((b.product.manufacturer_id, gap, False, "UNACCOUNTED"))
    for org, q, potential, bucket in pending:
        missing = bucket == "UNACCOUNTED"
        task = d.add(
            db,
            d.tasks,
            organization_id=org,
            recall_id=id,
            state="PENDING",
            quantity=q,
            potential=potential,
            kind="INVESTIGATE_DISCREPANCY"
            if missing
            else "VERIFY_BATCH_MATCH"
            if potential
            else "QUARANTINE_STOCK",
            priority="HIGH",
            due_at=d.now() + timedelta(hours=-1 if missing and cfg.demo else cfg.hours),
        )
        adjust(db, task["id"], bucket, False, q)
        note = d.add(
            db,
            d.notifications,
            task_id=task["id"],
            organization_id=org,
            demo=cfg.demo,
            result=None,
        )
        ctx.enqueue("dispatch", note["id"])
        ctx.log("assign", d.tasks, task["id"], current="PENDING", case=id)
    d.change(
        db,
        d.cases,
        id,
        state="IN_PROGRESS",
        graph=graph.model_dump(mode="json"),
        trace=result.model_dump(mode="json"),
    )
    ctx.log("traced", d.cases, id, previous="ACTIVE", current="IN_PROGRESS", case=id)


def process(ctx, kind, id):
    db = ctx.db
    if kind == "trace":
        return trace(ctx, id)
    if kind == "dispatch":
        job = public(c.NotificationJob, find(db, d.notifications, id))
        if cfg.demo or job.demo:
            result = c.NotificationResult(
                job_id=id, status="SIMULATED", reference="demo/disabled"
            )
        else:
            result = client.call("notifications/dispatch", job, ctx.cid)
            require(result.job_id == id and result.status in ["DELIVERED", "QUEUED"])
        d.change(db, d.notifications, id, result=result.model_dump(mode="json"))
        ctx.log("dispatch", d.notifications, id, current=result.status)
    else:
        doc = d.change(db, d.docs, id, status="PROCESSING")
        data = c.Extract(
            document_id=id,
            content_base64=base64.b64encode(doc["content"]).decode(),
            media_type=doc["media_type"],
            sha256=doc["sha256"],
        )
        result = client.call("documents/extract", data, ctx.cid)
        for r in result.records:
            require(r.document_id == id)
            d.add(
                db,
                d.records,
                document_id=id,
                fields=r.model_dump(mode="json")["fields"],
            )
        d.change(db, d.docs, id, status="REVIEW_REQUIRED")
        d.add(db, d.reviews, target_id=id, kind="document", resolved=False)
        ctx.log("extracted", d.docs, id, current="REVIEW_REQUIRED")


def once():
    with d.engine.begin() as db:
        j = (
            db.execute(
                d.s.select(d.jobs)
                .where(d.jobs.c.state == "PENDING")
                .order_by(d.jobs.c.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            .mappings()
            .first()
        )
        if not j:
            return False
        ctx = Context(db, find(db, d.users, j["actor_id"]), j["correlation_id"])
        d.change(db, d.jobs, j["id"], state="RUNNING", attempts=j["attempts"] + 1)
        try:
            with db.begin_nested():
                process(ctx, j["kind"], j["target_id"])
        except Exception as e:
            error = type(e).__name__
            logging.getLogger(__name__).error(
                "job_failed id=%s type=%s", j["id"], error
            )
            d.change(db, d.jobs, j["id"], state="FAILED", error=error)
            if j["kind"] == "extract":
                d.change(db, d.docs, j["target_id"], status="FAILED")
            ctx.log("failed", d.jobs, j["id"], current="FAILED")
        else:
            d.change(db, d.jobs, j["id"], state="DONE")
        return True


def escalate():
    from uuid import uuid4

    with d.engine.begin() as db:
        ctx = Context(
            db, {"id": None, "organization_id": None, "role": "ADMIN"}, uuid4()
        )
        for t in d.rows(
            db,
            d.tasks,
            d.tasks.c.due_at < d.now(),
            d.tasks.c.priority != "URGENT",
            d.tasks.c.state.in_(["PENDING", "ACKNOWLEDGED", "IN_PROGRESS"]),
        ):
            case = find(db, d.cases, t["recall_id"], True)
            current = find(db, d.tasks, t["id"], True)
            if (
                case["state"] != "IN_PROGRESS"
                or current["state"] != t["state"]
                or current["priority"] == "URGENT"
            ):
                continue
            act(
                ctx,
                t["id"],
                "escalate",
                c.Decision(
                    reason="Automatic deadline escalation", reference="system/deadline"
                ),
            )


if __name__ == "__main__":
    while True:
        if not once():
            escalate()
            time.sleep(2)
