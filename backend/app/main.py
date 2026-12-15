import base64
import csv
import io
import logging
import os
import time
from collections import defaultdict, deque
from datetime import timedelta
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from PIL import Image
from sqlalchemy.exc import IntegrityError, OperationalError

from . import client, ledger
from . import config as cfg
from . import contracts as c
from . import db as d
from .common import Context, batch, find, public
from .config import require
from .routes import register
from .scenario import digest

app = FastAPI(title="RecallShield", version="1.1.0")
hasher = PasswordHasher()
dummy = hasher.hash(str(uuid4()))
attempts: defaultdict[str, deque[float]] = defaultdict(deque)
mutex = Lock()


def error(req, status, message):
    return JSONResponse(
        {
            "code": f"HTTP_{status}",
            "message": message,
            "correlation_id": str(req.state.cid),
        },
        status_code=status,
    )


@app.exception_handler(HTTPException)
async def handle(req, exc):
    return error(req, exc.status_code, exc.detail)


@app.exception_handler(RequestValidationError)
async def invalid(req, exc):
    return error(req, 422, "Invalid request")


@app.exception_handler(IntegrityError)
async def conflict(req, exc):
    return error(req, 409, "Duplicate or inconsistent record")


@app.exception_handler(OperationalError)
async def unavailable(req, exc):
    return error(req, 503, "Database unavailable")


@app.exception_handler(client.Unavailable)
async def service(req, exc):
    return error(req, 503, "Service unavailable")


@app.middleware("http")
async def guard(req, call_next):
    req.state.cid = uuid4()
    if req.method == "POST":
        n = req.headers.get("content-length", "")
        if not n.isdigit() or len(n) > 10 or int(n) > cfg.limit + 8192:
            return error(req, 413, "Body missing length or too large")
    try:
        response = await call_next(req)
    except Exception as exc:
        logging.getLogger(__name__).error(
            "request_failed type=%s cid=%s", type(exc).__name__, req.state.cid
        )
        response = error(req, 500, "Internal error")
    response.headers["X-Correlation-ID"] = str(req.state.cid)
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("CORS_ORIGIN", "http://localhost:3000")],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


def enabled(db, user):
    if cfg.demo:
        return True
    org = find(db, d.orgs, user["organization_id"])
    return not org["name"].startswith("Demo ")


def login(req, body):
    with mutex:
        q = attempts[req.client.host]
        while q and q[0] < time.monotonic() - 60:
            q.popleft()
        require(len(q) < 30, "Login limit reached", 429)
        q.append(time.monotonic())
    with d.engine.begin() as db:
        people = d.rows(db, d.users, d.users.c.username == body.username)
        user = (
            people[0]
            if people
            else {"id": None, "organization_id": None, "password_hash": dummy}
        )
        try:
            ok = (
                hasher.verify(user["password_hash"], body.password)
                and bool(people)
                and enabled(db, user)
            )
        except VerificationError:
            ok = False
        Context(db, user, req.state.cid).log(
            "login" if ok else "login_failed", d.users, user["id"]
        )
    require(ok, "Invalid credentials", 401)
    return c.Token(
        access_token=jwt.encode(
            {"sub": str(user["id"]), "exp": d.now() + timedelta(hours=1)},
            cfg.secret,
            algorithm="HS256",
        )
    )


def identity(db, req):
    token = req.headers.get("authorization", "")
    require(token.startswith("Bearer "), "Login required", 401)
    try:
        sub = jwt.decode(
            token[7:],
            cfg.secret,
            algorithms=["HS256"],
            options={"require": ["exp", "sub"]},
        )["sub"]
        user = d.get(db, d.users, UUID(sub))
    except (jwt.InvalidTokenError, ValueError):
        user = None
    require(user and enabled(db, user), "Invalid or expired token", 401)
    return Context(db, user, req.state.cid)


def alert(db, row):
    ev = d.rows(db, d.sources, d.sources.c.alert_id == row["id"])[0]
    return public(
        c.RegulatoryAlert, dict(row, evidence=public(c.RegulatoryEvidence, ev))
    )


def ingest(ctx, body):
    db = ctx.db
    if body.mode == "HISTORICAL" and cfg.mock:
        a = c.AlertInput.model_validate_json(
            (Path(__file__).resolve().parents[1] / "historical.json").read_text()
        )
        result = c.EntityResolutionResult(
            batch_id=None, confidence=0, ambiguous=True, reference=a.evidence.reference
        )
    else:
        require(body.mode != "SYNTHETIC" or cfg.demo)
        a = client.call("alerts/ingest", body, ctx.cid)
        candidates = [
            batch(db, b["id"])
            for b in d.rows(db, d.batches, d.batches.c.batch_number == a.batch_number)
        ]
        result = client.call(
            "entities/resolve", c.Resolve(alert=a, candidates=candidates), ctx.cid
        )
        require(
            result.batch_id is None or result.batch_id in {b.id for b in candidates},
            "Unknown match",
            502,
        )
    ev = a.evidence
    require(
        ev.source_url == body.source_url
        and ev.mode == body.mode
        and ev.sha256 == digest(ev.excerpt.encode()),
        "Invalid evidence",
        502,
    )
    existing = d.rows(db, d.sources, d.sources.c.sha256 == ev.sha256)
    if existing:
        old = alert(db, find(db, d.alerts, existing[0]["alert_id"]))
        require(public(c.AlertInput, old.model_dump()) == a, "Source collision")
        return old
    row = d.add(
        db,
        d.alerts,
        **a.model_dump(exclude={"evidence"}),
        batch_id=result.batch_id,
        verified=False,
        resolution=result.model_dump(mode="json"),
    )
    d.add(db, d.sources, alert_id=row["id"], **dict(ev))
    d.add(db, d.reviews, target_id=row["id"], kind="alert", resolved=False)
    ctx.log("ingest", d.alerts, row["id"], ev, current="UNREVIEWED")
    return alert(db, row)


def document(db, row):
    return public(
        c.UploadedDocument,
        dict(
            row,
            records=[
                public(c.ExtractedRecord, r)
                for r in d.rows(db, d.records, d.records.c.document_id == row["id"])
            ],
        ),
    )


def upload(ctx, file):
    data = file.file.read(cfg.limit + 1)
    require(0 < len(data) <= cfg.limit, "Invalid size", 413)
    media = file.content_type
    try:
        if media == "application/pdf":
            valid = data.startswith(b"%PDF-") and b"%%EOF" in data[-1024:]
        elif media == "text/csv":
            lines = csv.reader(io.StringIO(data.decode("utf-8-sig")), strict=True)
            width = len(next(lines))
            valid = (
                width >= 2
                and len(next(lines)) == width
                and all(len(r) == width for r in lines)
                and b"\0" not in data
            )
        elif media in ("image/png", "image/jpeg"):
            with Image.open(io.BytesIO(data)) as img:
                valid = (
                    img.format == media.split("/")[1].upper()
                    and img.width * img.height <= 20000000
                )
                img.verify()
        else:
            valid = False
    except (
        OSError,
        ValueError,
        StopIteration,
        csv.Error,
        Image.DecompressionBombError,
        SyntaxError,
    ):
        valid = False
    require(valid, "Unsupported or malformed file", 415)
    row = d.add(
        ctx.db,
        d.docs,
        organization_id=ctx.org,
        sha256=digest(data),
        content=data,
        media_type=media,
        status="UPLOADED",
    )
    ctx.enqueue("extract", row["id"])
    ctx.log("upload", d.docs, row["id"])
    return document(ctx.db, row)


def listing(ctx, path, id, page, size):
    db = ctx.db
    table = {
        "alerts": d.alerts,
        "inventory": d.inventory,
        "organizations": d.orgs,
        "batches": d.batches,
        "recalls": d.cases,
        "tasks": d.tasks,
        "recalls/{id}/tasks": d.tasks,
        "notifications": d.notifications,
        "audit-logs": d.audit,
        "reviews": d.reviews,
    }[path]
    filters = []
    if id:
        find(db, d.cases, id)
        filters.append(table.c.recall_id == id)
    if not ctx.staff:
        ctx.authorize(path not in ("reviews", "alerts"))
        if table is d.orgs:
            filters.append(table.c.id == ctx.org)
        elif table is d.cases:
            filters.append(
                table.c.id.in_(
                    d.s.select(d.tasks.c.recall_id).where(
                        d.tasks.c.organization_id == ctx.org
                    )
                )
            )
        elif table is d.batches:
            filters.append(
                table.c.id.in_(
                    d.s.select(d.inventory.c.batch_id).where(
                        d.inventory.c.organization_id == ctx.org
                    )
                )
            )
        else:
            filters.append(table.c.organization_id == ctx.org)
    total = db.scalar(d.s.select(d.s.func.count()).select_from(table).where(*filters))
    items = []
    for raw in db.execute(
        d.s.select(table)
        .where(*filters)
        .order_by(table.c.created_at.desc(), table.c.id)
        .limit(size)
        .offset((page - 1) * size)
    ).mappings():
        row = dict(raw)
        if table is d.audit:
            row["timestamp"] = row["created_at"]
        items.append(
            alert(db, row)
            if table is d.alerts
            else batch(db, row["id"])
            if table is d.batches
            else public(c.pages[path], row)
        )
    return dict(items=items, total=total, page=page, size=size)


def dispatch(request, path, id=None, body=None, page=None, size=None, file=None):
    if path in ("health", "ready"):
        if path == "ready":
            with d.engine.connect() as db:
                db.execute(d.s.select(d.jobs.c.id).limit(1))
            client.ready()
        return c.Health(status="ok" if path == "health" else "ready", mock=cfg.mock)
    if path == "auth/login":
        return login(request, body)
    with d.engine.begin() as db:
        ctx = identity(db, request)
        if path == "auth/me":
            return public(c.User, ctx.user)
        if page:
            return listing(ctx, path, id, page, size)
        if path == "dashboard/summary":
            ts = d.rows(
                db,
                d.tasks,
                *([] if ctx.staff else [d.tasks.c.organization_id == ctx.org]),
            )
            return c.Dashboard(
                alerts=len(d.rows(db, d.alerts)) if ctx.staff else 0,
                recalls=len(d.rows(db, d.cases))
                if ctx.staff
                else len({t["recall_id"] for t in ts}),
                pending_tasks=sum(t["state"] != "VERIFIED" for t in ts),
                demo=cfg.demo,
                mock=cfg.mock,
            )
        if path == "documents/upload":
            return upload(ctx, file)
        if path == "documents/{id}/content":
            row = ctx.scoped(find(db, d.docs, id))
            ctx.log("read_evidence", d.docs, id)
            return c.Extract(
                document_id=id,
                sha256=row["sha256"],
                media_type=row["media_type"],
                content_base64=base64.b64encode(row["content"]).decode(),
            )
        if path == "tasks/{id}/history":
            ctx.scoped(find(db, d.tasks, id))
            return c.EvidenceHistory(
                movements=[
                    public(c.MovementRecord, m)
                    for m in sorted(
                        d.rows(db, d.moves, d.moves.c.task_id == id),
                        key=lambda r: r["created_at"],
                    )
                ]
            )
        if path == "documents/{id}":
            return document(db, ctx.scoped(find(db, d.docs, id)))
        if path == "jobs/{id}":
            return public(c.BackgroundJob, ctx.scoped(find(db, d.jobs, id)))
        if path.endswith("/retry"):
            if path.startswith("documents"):
                ctx.scoped(find(db, d.docs, id))
                id = d.rows(db, d.jobs, d.jobs.c.target_id == id)[0]["id"]
            j = ctx.scoped(find(db, d.jobs, id, True))
            require(j["state"] == "FAILED")
            if j["kind"] == "extract":
                d.change(db, d.docs, j["target_id"], status="UPLOADED")
            ctx.log("retry", d.jobs, id, body)
            return public(
                c.BackgroundJob, d.change(db, d.jobs, id, state="PENDING", error=None)
            )
        action = path.split("/")[-1]
        if path.startswith("tasks/"):
            return ledger.act(ctx, id, action, body)
        if path == "recalls/{id}":
            ctx.authorize(
                ctx.staff
                or d.rows(
                    db,
                    d.tasks,
                    d.tasks.c.recall_id == id,
                    d.tasks.c.organization_id == ctx.org,
                )
            )
            return public(c.RecallCase, find(db, d.cases, id))
        ctx.authorize(ctx.staff)
        if path == "alerts/{id}/resolution":
            return find(db, d.alerts, id)["resolution"]
        if path == "recalls/{id}/trace" and request.method == "GET":
            trace = find(db, d.cases, id)["trace"]
            require(trace, "Trace first")
            return trace
        if path == "demo/run":
            ctx.authorize(cfg.demo)
            return client.call("simulations/run", body, ctx.cid)
        if path == "alerts/ingest":
            return ingest(ctx, body)
        if path == "alerts/{id}":
            return alert(db, find(db, d.alerts, id))
        if path in ["alerts/{id}/review", "documents/{id}/review"]:
            review = d.rows(
                db,
                d.reviews,
                d.reviews.c.target_id == id,
                d.reviews.c.resolved.is_(False),
                lock=True,
            )
            require(review, "No pending review")
            d.change(db, d.reviews, review[0]["id"], resolved=True)
            if path.startswith("alerts"):
                a = find(db, d.alerts, id)
                b = batch(db, body.batch_id)
                require(a["batch_number"] == b.batch_number, "Check batch number")
                ctx.log(
                    "match_review", d.alerts, id, body, str(a["batch_id"]), str(b.id)
                )
                return alert(
                    db, d.change(db, d.alerts, id, batch_id=b.id, verified=True)
                )
            ctx.log("document_review", d.docs, id, body, "REVIEW_REQUIRED", "COMPLETED")
            return document(db, d.change(db, d.docs, id, status="COMPLETED"))
        if path == "recalls":
            a = find(db, d.alerts, body.alert_id, True)
            require(a["verified"] and a["batch_id"], "Review required")
            row = d.add(
                db,
                d.cases,
                alert_id=a["id"],
                batch_id=a["batch_id"],
                state="DRAFT",
                graph=None,
                trace=None,
            )
            ctx.log("draft", d.cases, row["id"], current="DRAFT", case=row["id"])
            return public(c.RecallCase, row)
        if action == "graph":
            graph = find(db, d.cases, id)["graph"]
            require(graph, "Trace first")
            return graph
        if action == "reconciliation":
            return ledger.summary(db, find(db, d.cases, id, True))
        return ledger.lifecycle(ctx, id, action, body)


register(app, dispatch)
