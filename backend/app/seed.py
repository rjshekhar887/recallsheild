import os
import sys

from argon2 import PasswordHasher

from . import config as cfg
from . import db as d
from .scenario import scenario, uid


def seed(db):
    if not cfg.demo or d.engine.url.database not in ("rs_demo", "rs_test"):
        raise RuntimeError("Demo database required")
    password = os.environ["DEMO_PASSWORD"]
    if len(password) < 12:
        raise RuntimeError("Set a random demo password")
    pairs = scenario()
    for o in pairs["graph/build"][0].organizations:
        d.add(db, d.orgs, **dict(o))
    for i, k in [(11, "ADMIN"), (12, "REGULATORY_OFFICER")]:
        d.add(db, d.orgs, id=uid(i), name="Demo " + k, kind=k)
    for o in d.rows(db, d.orgs):
        d.add(
            db,
            d.users,
            organization_id=o["id"],
            username=o["kind"].lower() + str(o["id"].int),
            role=o["kind"],
            password_hash=PasswordHasher().hash(password),
        )
    for b in pairs["entities/resolve"][0].candidates:
        if not d.get(db, d.products, b.product.id):
            d.add(db, d.products, **dict(b.product))
        d.add(
            db, d.batches, product_id=b.product.id, **b.model_dump(exclude={"product"})
        )
    build = pairs["graph/build"][0]
    for t in build.transactions:
        d.add(db, d.transactions, **dict(t))
    for i in build.inventory:
        d.add(db, d.inventory, **dict(i))


if __name__ == "__main__":
    with d.engine.begin() as db:
        if "--reset" in sys.argv:
            if not (
                cfg.demo
                and d.engine.url.database == "rs_demo"
                and d.engine.url.host in ["postgres", "localhost", "127.0.0.1"]
                and os.getenv("RESET_DEMO") == "erase-rs-demo"
            ):
                raise RuntimeError("Reset blocked")
            for t in reversed(d.meta.sorted_tables):
                db.execute(t.delete())
        if not d.rows(db, d.orgs):
            seed(db)
