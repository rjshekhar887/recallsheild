from collections import Counter

from . import contracts as c
from . import db as d
from .common import batch, find, public
from .config import require

WITHDRAWN = {"QUARANTINED", "RETURNED", "DESTROYED"}


def pct(n, total):
    return round(100 * n / total, 2) if total else None


def summary(db, case):
    b = batch(db, case["batch_id"])
    tasks = d.rows(db, d.tasks, d.tasks.c.recall_id == case["id"])
    counts = Counter()
    potential = pending = overdue = response = verified = 0
    for t in tasks:
        lines = d.rows(db, d.balances, d.balances.c.task_id == t["id"])
        require(sum(r["quantity"] for r in lines) == t["quantity"], "Ledger mismatch")
        if t["potential"]:
            potential += t["quantity"]
        else:
            for r in lines:
                counts[r["disposition"], r["verified"]] += r["quantity"]
        if t["state"] != "VERIFIED":
            pending += 1
            overdue += int(t["due_at"] < d.now())
        else:
            verified += 1
        response += int(
            bool(
                d.rows(
                    db,
                    d.notifications,
                    d.notifications.c.task_id == t["id"],
                    d.notifications.c.acknowledged_at.is_not(None),
                )
            )
        )
    accounted = sum(q for (k, v), q in counts.items() if k != "UNACCOUNTED")
    withdrawn = sum(q for (k, v), q in counts.items() if v and k in WITHDRAWN)
    total = b.total
    if total is not None:
        gap = total - potential - sum(counts.values())
        require(gap >= 0, "Quantities exceed batch")
        counts["UNACCOUNTED", False] += gap
    return c.ReconciliationSummary(
        unit=b.unit,
        total=total,
        confirmed=accounted,
        potential=potential,
        accounted=accounted,
        verified_withdrawal=withdrawn,
        unaccounted=None if total is None else total - accounted - potential,
        reconciliation_pct=pct(accounted, total),
        withdrawal_pct=pct(withdrawn, total),
        response_pct=pct(response, len(tasks)),
        evidence_pct=pct(verified, len(tasks)),
        pending=pending,
        overdue=overdue,
        dispositions=[
            c.InventoryDisposition(disposition=k, verified=v, quantity=q)
            for (k, v), q in sorted(counts.items())
            if q
        ],
    )


def adjust(db, tid, bucket, verified, delta):
    lines = d.rows(
        db,
        d.balances,
        d.balances.c.task_id == tid,
        d.balances.c.disposition == bucket,
        d.balances.c.verified == verified,
        lock=True,
    )
    if lines:
        r = lines[0]
        require(r["quantity"] + delta >= 0, "Insufficient stock")
        d.change(db, d.balances, r["id"], quantity=r["quantity"] + delta)
    else:
        require(delta >= 0)
        d.add(
            db,
            d.balances,
            task_id=tid,
            disposition=bucket,
            verified=verified,
            quantity=delta,
        )


def move(db, t, case, m):
    tid = t["id"]
    require(m.unit == batch(db, case["batch_id"]).unit, "Unit mismatch")
    require(
        m.destination != m.source and m.destination not in ("UNACCOUNTED", "CONFIRMED"),
        "Invalid disposition",
    )
    doc = find(db, d.docs, m.document_id)
    require(
        doc["organization_id"] == t["organization_id"] and doc["status"] == "COMPLETED",
        "Reviewed evidence required",
    )
    require(
        not d.rows(
            db,
            d.moves,
            d.moves.c.document_id == m.document_id,
            d.moves.c.state != "REJECTED",
        ),
        "Evidence already used",
    )
    remaining = m.quantity
    debits = []
    for r in d.rows(
        db,
        d.balances,
        d.balances.c.task_id == tid,
        d.balances.c.disposition == m.source,
        lock=True,
    ):
        take = min(remaining, r["quantity"])
        if take:
            adjust(db, tid, m.source, r["verified"], -take)
            debits.append([r["verified"], take])
            remaining -= take
    require(not remaining, "Insufficient stock")
    adjust(db, tid, m.destination, False, m.quantity)
    d.add(db, d.moves, task_id=tid, **dict(m), state="SUBMITTED", debits=debits)


def act(ctx, id, action, body):
    db = ctx.db
    case = find(db, d.cases, find(db, d.tasks, id)["recall_id"], True)
    t = ctx.scoped(find(db, d.tasks, id, True))
    prev = t["state"]
    require(case["state"] == "IN_PROGRESS", "Case is not open for action")
    changes = {}
    if action == "acknowledge":
        ctx.authorize(ctx.org == t["organization_id"])
        require(prev in ("PENDING", "ESCALATED"))
        db.execute(
            d.notifications.update()
            .where(d.notifications.c.task_id == id)
            .values(acknowledged_at=d.now())
        )
        state = "ACKNOWLEDGED"
    elif action == "confirm":
        ctx.authorize(ctx.staff)
        require(t["potential"] and prev == "ACKNOWLEDGED")
        changes["potential"] = False
        state = "IN_PROGRESS"
    elif action == "escalate":
        ctx.authorize(ctx.staff)
        require(prev in ("PENDING", "ACKNOWLEDGED", "IN_PROGRESS"))
        changes["priority"] = "URGENT"
        state = "ESCALATED"
    elif action == "evidence":
        ctx.authorize(ctx.org == t["organization_id"])
        existing = d.rows(db, d.moves, d.moves.c.key == body.key)
        if existing:
            require(
                existing[0]["task_id"] == id
                and public(c.Movement, existing[0]) == body,
                "Idempotency key reused",
            )
            return public(c.RecallTask, t)
        require(
            prev in ("ACKNOWLEDGED", "IN_PROGRESS", "VERIFIED") and not t["potential"]
        )
        move(db, t, case, body)
        state = "EVIDENCE_SUBMITTED"
    else:
        ctx.authorize(ctx.staff)
        require(prev == "EVIDENCE_SUBMITTED")
        (m,) = d.rows(
            db, d.moves, d.moves.c.task_id == id, d.moves.c.state == "SUBMITTED"
        )
        adjust(db, id, m["destination"], False, -m["quantity"])
        if action == "reject":
            for v, q in m["debits"]:
                adjust(db, id, m["source"], v, q)
            state = "IN_PROGRESS"
        else:
            adjust(db, id, m["destination"], True, m["quantity"])
            state = (
                "IN_PROGRESS"
                if any(
                    r["quantity"] and not r["verified"]
                    for r in d.rows(db, d.balances, d.balances.c.task_id == id)
                )
                else "VERIFIED"
            )
        d.change(
            db, d.moves, m["id"], state="REJECTED" if action == "reject" else "VERIFIED"
        )
    ctx.log(action, d.tasks, id, body, prev, state, case["id"])
    result = d.change(db, d.tasks, id, state=state, **changes)
    summary(db, case)
    return public(c.RecallTask, result)


def lifecycle(ctx, id, action, body):
    ctx.authorize(ctx.staff)
    db = ctx.db
    case = find(db, d.cases, id, True)
    prev = case["state"]
    if action == "trace":
        require(prev in ("ACTIVE", "IN_PROGRESS"))
        ctx.log(action, d.cases, id, body, case=id)
        return public(c.BackgroundJob, ctx.enqueue("trace", id))
    transitions = {
        "review": (["DRAFT"], "UNDER_REVIEW"),
        "activate": (["UNDER_REVIEW"], "ACTIVE"),
        "submit": (["IN_PROGRESS"], "AWAITING_VERIFICATION"),
        "close": (["AWAITING_VERIFICATION"], "CLOSED"),
        "reopen": (["CLOSED", "AWAITING_VERIFICATION"], "IN_PROGRESS"),
        "exception": (["AWAITING_VERIFICATION"], "AWAITING_VERIFICATION"),
    }
    allowed, state = transitions[action]
    require(prev in allowed, "Invalid transition")
    if action == "activate":
        alert = find(db, d.alerts, case["alert_id"])
        require(
            alert["verified"] and alert["batch_id"] == case["batch_id"],
            "Review source and match first",
        )
    if action in ("submit", "close", "exception"):
        s = summary(db, case)
        require(
            s.total
            and not (s.pending or s.potential or s.unaccounted)
            and s.evidence_pct == 100
            and all(x.verified for x in s.dispositions),
            "Unresolved inventory or evidence",
        )
        if action == "exception":
            ctx.authorize(ctx.user["role"] == "REGULATORY_OFFICER")
        if action == "close" and s.verified_withdrawal != s.total:
            logs = d.rows(
                db,
                d.audit,
                d.audit.c.entity_id == id,
                d.audit.c.action.in_(["submit", "exception"]),
            )
            require(
                max(logs, key=lambda r: r["created_at"])["action"] == "exception",
                "Regulatory exception required",
            )
    ctx.log(action, d.cases, id, body, prev, state, id)
    return public(c.RecallCase, d.change(db, d.cases, id, state=state))
