import base64
import hashlib
from uuid import UUID

from . import contracts as c


def uid(n):
    return UUID(int=n)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def scenario():
    orgs = [
        c.Organization(id=uid(i), kind=k, name=f"Demo {k} {i}")
        for i, k in enumerate(
            ["MANUFACTURER"]
            + ["DISTRIBUTOR"] * 2
            + ["PHARMACY"] * 5
            + ["HOSPITAL"] * 2,
            1,
        )
    ]
    batches = [
        c.MedicineBatch(
            id=uid(100 + i),
            product=c.Product(
                id=uid(50 + i % 2),
                manufacturer_id=uid(1),
                name=f"Synthetic sample {i % 2}",
                strength="10 mg",
                dosage_form="tablet",
                packaging="10 per pack",
            ),
            batch_number=f"DEMO-{i}",
            total=1000,
            unit="pack",
        )
        for i in range(10)
    ]
    b = batches[0]
    tx = [
        c.DistributionTransaction(
            id=uid(200 + i),
            sender_id=uid(a),
            recipient_id=uid(z) if z else None,
            batch_id=b.id,
            quantity=q,
            unit=b.unit,
            reference=f"synthetic/invoice/{i}",
        )
        for i, (a, z, q) in enumerate(
            [
                (1, 2, 500),
                (1, 3, 500),
                (2, 4, 400),
                (2, 5, 100),
                (3, 9, 450),
                (3, None, 50),
            ]
        )
    ]
    inv = [
        c.InventoryRecord(
            id=uid(300 + i),
            organization_id=uid(i),
            batch_id=b.id,
            quantity=q,
            unit=b.unit,
            reference=f"synthetic/count/{i}",
        )
        for i, q in [(4, 400), (5, 100), (9, 450)]
    ]
    build = c.Build(batch=b, organizations=orgs, transactions=tx, inventory=inv)
    graph = c.Graph(
        nodes=[c.SupplyChainNode(id=o.id, name=o.name) for o in orgs],
        edges=[c.SupplyChainEdge(**t.model_dump()) for t in tx],
    )
    trace = c.TraceResult(
        batch_id=b.id,
        unit=b.unit,
        locations=[
            c.Location(
                organization_id=r.organization_id,
                quantity=r.quantity,
                potential=r.id == uid(305),
                reference=r.reference,
            )
            for r in inv
        ],
        unknown=50,
    )
    src = c.Ingest(source_url="https://example.invalid/synthetic", mode="SYNTHETIC")
    excerpt = "Synthetic sample 0 DEMO-0"
    alert = c.AlertInput(
        classification="QUALITY_ALERT",
        product_name=b.product.name,
        batch_number=b.batch_number,
        evidence=c.RegulatoryEvidence(
            **src.model_dump(),
            published=None,
            excerpt=excerpt,
            sha256=digest(excerpt.encode()),
            reference="synthetic/p1",
        ),
    )
    raw = b"batch,quantity\nDEMO-0,400\n"
    doc = c.Extract(
        document_id=uid(400),
        media_type="text/csv",
        sha256=digest(raw),
        content_base64=base64.b64encode(raw).decode(),
    )
    record = c.ExtractedRecord(
        document_id=doc.document_id,
        fields=[
            c.ExtractedField(
                name="batch",
                original="DEMO-0",
                normalized="DEMO-0",
                confidence=0.8,
                reference="csv/2/1",
            )
        ],
    )
    notify = c.NotificationJob(
        id=uid(600), task_id=uid(500), organization_id=uid(4), demo=True
    )
    pairs = [
        (src, alert),
        (doc, c.Extraction(records=[record])),
        (
            c.Resolve(alert=alert, candidates=batches),
            c.EntityResolutionResult(
                batch_id=b.id, confidence=0.8, ambiguous=True, reference="synthetic/p1"
            ),
        ),
        (build, graph),
        (c.TraceRequest(**dict(build), graph=graph), trace),
        (
            notify,
            c.NotificationResult(
                job_id=notify.id, status="SIMULATED", reference="synthetic/preview"
            ),
        ),
        (c.Simulation(seed=42), c.SimulationResult(**dict(build), seed=42, unknown=50)),
    ]
    return dict(zip(c.internal, pairs, strict=True))
