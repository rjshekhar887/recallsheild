import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app import client, config, ledger, worker
from app import db as d
from app.main import app
from app.scenario import scenario, uid
from app.seed import seed

api = TestClient(app)
decision = {"reason": "Synthetic inspection", "reference": "sample/42"}


def call(path, body=None, token="", status=200, files=None):
    r = api.request(
        "POST" if body is not None or files else "GET",
        "/api/v1/" + path,
        json=body,
        files=files,
        headers={"Authorization": "Bearer " + token},
    )
    assert r.status_code == status, (path, r.text)
    return r.json()


def login(username):
    return call(
        "auth/login", dict(username=username, password=os.environ["DEMO_PASSWORD"])
    )["access_token"]


@pytest.fixture(scope="module")
def admin():
    assert (
        config.demo
        and config.mock
        and d.engine.url.database == "rs_test"
        and d.engine.url.host in ("localhost", "127.0.0.1")
    )
    with d.engine.begin() as db:
        for t in reversed(d.meta.sorted_tables):
            db.execute(t.delete())
        seed(db)
    return login("admin11")


def test_access(admin):
    assert api.get("/ready").status_code == 200
    assert api.get("/health").status_code == 200
    call("auth/me", status=401)
    call("auth/me", token=admin + "a", status=401)
    call("auth/login", dict(username="admin11", password="bad"), status=401)
    assert call("auth/me", token=admin)["role"] == "ADMIN"
    p = login("pharmacy4")
    call("reviews", token=p, status=403)
    assert call("inventory", token=p)["total"] == 1
    call(
        "documents/upload",
        token=p,
        files={"file": ("x.pdf", b"bad", "application/pdf")},
        status=415,
    )
    for path in [
        "dashboard/summary",
        "organizations",
        "inventory",
        "batches",
        "notifications",
        "audit-logs",
        "reviews",
        "tasks",
        "alerts",
        "recalls",
    ]:
        call(path, token=admin)


def test_db(admin):
    for values in [dict(quantity=-1), dict(quantity=400, reference="second")]:
        with pytest.raises(IntegrityError), d.engine.begin() as db:
            row = d.rows(db, d.inventory)[0]
            if values["quantity"] < 0:
                d.change(db, d.inventory, row["id"], **values)
            else:
                d.add(db, d.inventory, **{**row, **values, "id": uuid4()})
    assert ledger.pct(1, 0) is None and ledger.pct(1, None) is None


def test_workflow(admin):
    def staff(p, b=None, status=200):
        return call(p, b, admin, status)

    src = scenario()["alerts/ingest"][0].model_dump()
    a = staff("alerts/ingest", src)
    assert staff("alerts/ingest", src) == a
    staff("recalls", dict(alert_id=a["id"]), 409)
    staff("alerts/" + a["id"] + "/review", dict(decision, batch_id=str(uid(100))))
    rid = staff("recalls", dict(alert_id=a["id"]))["id"]
    path = "recalls/" + rid + "/"
    staff(path + "activate", decision, 409)
    staff(path + "review", decision)
    staff(path + "activate", decision)
    job = staff(path + "trace", decision)
    assert staff(path + "trace", decision)["id"] == job["id"]
    while worker.once():
        pass
    assert staff("jobs/" + job["id"])["state"] == "DONE"
    worker.escalate()
    assert staff(path + "graph")["edges"]
    tasks = staff(path + "tasks")["items"]
    assert len(tasks) == 4 and any(t["state"] == "ESCALATED" for t in tasks)
    assert all(
        n["result"]["status"] == "SIMULATED" for n in staff("notifications")["items"]
    )

    def summary():
        return staff(path + "reconciliation")

    s = summary()
    assert (
        s["potential"],
        s["unaccounted"],
        s["confirmed"],
        s["verified_withdrawal"],
    ) == (100, 50, 850, 0)
    staff(path + "submit", decision, 409)
    outsider = login("pharmacy6")
    call(path + "close", decision, outsider, 403)
    for t in tasks:
        org = int(t["organization_id"][-2:], 16)
        token = login(
            {1: "manufacturer1", 4: "pharmacy4", 5: "pharmacy5", 9: "hospital9"}[org]
        )
        p = "tasks/" + t["id"] + "/"
        call(p + "acknowledge", decision, outsider, 403)
        call(p + "acknowledge", decision, token)
        if t["potential"]:
            staff(p + "confirm", decision)
        for step in range(2 if org == 4 else 1):
            files = {
                "file": ("a.csv", f"batch,step\nDEMO-0,{step}\n".encode(), "text/csv")
            }
            doc = call("documents/upload", token=token, files=files)
            call("documents/upload", token=token, files=files, status=409)
            assert worker.once()
            docpath = "documents/" + doc["id"]
            call(docpath, token=outsider, status=403)
            assert staff(docpath)["status"] == "REVIEW_REQUIRED"
            staff(docpath + "/review", decision)
            m = dict(
                decision,
                key=str(uuid4()),
                document_id=doc["id"],
                quantity=t["quantity"],
                unit="pack",
                source="QUARANTINED"
                if step
                else ("UNACCOUNTED" if org == 1 else "CONFIRMED"),
                destination="RETURNED" if step else "QUARANTINED",
            )
            call(p + "evidence", dict(m, unit="tablet"), token, 409)
            call(p + "evidence", dict(m, quantity=1001), token, 409)
            with ThreadPoolExecutor(2) as pool:
                replies = list(
                    pool.map(lambda _: call(p + "evidence", m, token), range(2))
                )
            assert replies[0] == replies[1]
            if org == 4 and not step:
                staff(p + "reject", decision)
                call(p + "evidence", dict(m, key=str(uuid4())), token)
            staff(p + "verify", decision)
    s = summary()
    assert (
        s["verified_withdrawal"] == 1000
        and s["withdrawal_pct"] == 100
        and s["pending"] == 0
    )
    assert {x["disposition"]: x["quantity"] for x in s["dispositions"]} == {
        "RETURNED": 400,
        "QUARANTINED": 600,
    }
    staff(path + "submit", decision)
    assert staff(path + "close", decision)["state"] == "CLOSED"
    staff(path + "reopen", decision)
    assert staff("audit-logs")["total"] > 20
    assert staff("demo/run", {"seed": 42})["unknown"] == 50


@pytest.mark.parametrize("path", list(scenario()))
def test_http(monkeypatch, path):
    a, b = scenario()[path]
    monkeypatch.setattr(config, "mock", False)
    for k in ["AI_URL", "SUPPLY_URL", "INTERNAL_TOKEN"]:
        monkeypatch.setenv(k, "http://example.invalid")

    def post(url, **kw):
        assert kw["json"] == a.model_dump(mode="json")
        return httpx.Response(
            200, json=b.model_dump(mode="json"), request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(httpx, "post", post)
    assert client.call(path, a, uuid4()) == b
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kw: httpx.Response(
            200, json={}, request=httpx.Request("POST", url)
        ),
    )
    with pytest.raises(client.Unavailable):
        client.call(path, a, uuid4())


def test_timeout(monkeypatch):
    monkeypatch.setattr(config, "mock", False)
    monkeypatch.setenv("SUPPLY_URL", "http://example.invalid")
    monkeypatch.setenv("INTERNAL_TOKEN", "test")
    attempts = []

    def fail(*args, **kw):
        attempts.append(1)
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(httpx, "post", fail)
    with pytest.raises(client.Unavailable):
        client.call("graph/build", scenario()["graph/build"][0], uuid4())
    assert len(attempts) == 3
