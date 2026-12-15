import os
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, status

from app.schemas.models import (
    Build,
    Graph,
    NotificationJob,
    NotificationResult,
    Simulation,
    TraceRequest,
)
from app.notifications.dispatcher import dispatcher
from app.simulation.generator import generate_simulation

app = FastAPI(title="RecallShield Supply Chain Intelligence Engine", version="0.2.0")


def require_internal_token(
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    configured = os.getenv("INTERNAL_TOKEN")
    if not configured:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="INTERNAL_TOKEN is not configured")
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or token != configured:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid internal token")


@app.get("/health")
def health():
    return {"status": "ok", "mock": os.getenv("MOCK_SERVICES", "true").lower() == "true"}


@app.get("/ready")
def ready():
    return {"status": "ready", "mock": os.getenv("MOCK_SERVICES", "true").lower() == "true"}


@app.post("/internal/v1/graph/build", dependencies=[Depends(require_internal_token)])
def graph_build(req: Build) -> Graph:
    nodes = {str(org.id): {"id": org.id, "name": org.name} for org in req.organizations}
    for tx in req.transactions:
        if str(tx.sender_id) not in nodes:
            nodes[str(tx.sender_id)] = {"id": tx.sender_id, "name": "Unknown organization"}
        if tx.recipient_id is not None and str(tx.recipient_id) not in nodes:
            nodes[str(tx.recipient_id)] = {"id": tx.recipient_id, "name": "Unknown destination"}

    edges = []
    seen_ids = set()
    for tx in req.transactions:
        if tx.id in seen_ids:
            continue
        seen_ids.add(tx.id)
        edges.append(tx.model_dump(mode="json"))
    return Graph.model_validate({
        "nodes": list(nodes.values()),
        "edges": edges,
    })


@app.post("/internal/v1/recalls/trace", dependencies=[Depends(require_internal_token)])
def trace(req: TraceRequest):
    unique_inventory = {}
    for inv in req.inventory:
        record_id = str(inv.id)
        previous = unique_inventory.get(record_id)
        if previous is not None:
            identity_fields = (
                "organization_id",
                "batch_id",
                "quantity",
                "unit",
                "reference",
            )
            previous_values = previous.model_dump(mode="json")
            current_values = inv.model_dump(mode="json")
            if any(previous_values[field] != current_values[field] for field in identity_fields):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={
                        "code": "CONFLICTING_INVENTORY_RECORD_UUID",
                        "message": f"Inventory record UUID {record_id} is reused with conflicting values.",
                    },
                )
        else:
            unique_inventory[record_id] = inv

    reachable = set()
    manufacturer_id = str(req.batch.product.manufacturer_id)
    queue = [manufacturer_id]
    seen = set(queue)
    while queue:
        current = queue.pop(0)
        reachable.add(current)
        for tx in req.transactions:
            if str(tx.batch_id) != str(req.batch.id):
                continue
            if str(tx.sender_id) == current and tx.recipient_id is not None:
                recipient = str(tx.recipient_id)
                if recipient not in seen:
                    seen.add(recipient)
                    queue.append(recipient)

    locations = []
    accounted = set()
    matching_inventory = []
    for inv in unique_inventory.values():
        if str(inv.batch_id) != str(req.batch.id):
            continue
        matching_inventory.append(inv)

    for inv in matching_inventory:
        oid = str(inv.organization_id)
        if oid in accounted:
            continue
        accounted.add(oid)
        matching = [
            r for r in matching_inventory
            if str(r.organization_id) == oid
        ]
        quantity = sum(r.quantity for r in matching if r.unit == req.batch.unit)
        matching_references = [r.reference for r in matching if r.unit == req.batch.unit]
        references = matching_references or [r.reference for r in matching]
        if not references:
            continue
        uncertain_unit = any(r.unit != req.batch.unit for r in matching)
        potential = oid not in reachable or uncertain_unit
        locations.append({
            "organization_id": inv.organization_id,
            "quantity": quantity,
            "potential": potential,
            "reference": references[0],
        })

    matching_quantity = sum(r.quantity for r in matching_inventory if r.unit == req.batch.unit)
    if req.batch.total is not None and matching_quantity > req.batch.total:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVENTORY_TOTAL_EXCEEDS_BATCH",
                "message": (
                    f"Distinct inventory records in unit {req.batch.unit} total "
                    f"{matching_quantity}, exceeding batch total {req.batch.total}."
                ),
            },
        )

    unknown = None
    if req.batch.total is not None:
        has_mixed_units = any(r.unit != req.batch.unit for r in matching_inventory)
        if not has_mixed_units:
            unknown = req.batch.total - matching_quantity

    return {
        "batch_id": req.batch.id,
        "unit": req.batch.unit,
        "locations": locations,
        "unknown": unknown,
    }


@app.post("/internal/v1/notifications/dispatch", dependencies=[Depends(require_internal_token)])
def notify(job: NotificationJob) -> NotificationResult:
    return dispatcher.dispatch(job)


@app.post("/internal/v1/simulations/run", dependencies=[Depends(require_internal_token)])
def simulate(req: Simulation):
    return generate_simulation(req.seed)
