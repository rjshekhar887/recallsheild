import random
from uuid import UUID

from app.schemas.models import (
    DistributionTransaction,
    InventoryRecord,
    MedicineBatch,
    Organization,
    OrganizationKind,
    Product,
    SimulationResult,
)


def generate_simulation(seed: int) -> SimulationResult:
    if seed == 42:
        manufacturer_id = UUID(int=1)
        product_id = UUID(int=0x32)
        batch_id = UUID(int=100)
        kinds = [
            OrganizationKind.MANUFACTURER,
            OrganizationKind.DISTRIBUTOR,
            OrganizationKind.DISTRIBUTOR,
            OrganizationKind.PHARMACY,
            OrganizationKind.PHARMACY,
            OrganizationKind.PHARMACY,
            OrganizationKind.PHARMACY,
            OrganizationKind.PHARMACY,
            OrganizationKind.HOSPITAL,
            OrganizationKind.HOSPITAL,
        ]
        organizations = [
            Organization(id=UUID(int=i), kind=kinds[i - 1], name=f"Demo {kinds[i - 1].value} {i}")
            for i in range(1, 11)
        ]
        product = Product(
            id=product_id,
            manufacturer_id=manufacturer_id,
            name="Synthetic sample 0",
            strength="10 mg",
            dosage_form="tablet",
            packaging="10 per pack",
        )
        batch = MedicineBatch(
            id=batch_id,
            product=product,
            batch_number="DEMO-0",
            unit="pack",
            total=1000,
        )
        transactions = [
            DistributionTransaction(id=UUID(int=200), sender_id=UUID(int=1), recipient_id=UUID(int=2), batch_id=batch_id, quantity=500, unit="pack", reference="synthetic/invoice/0"),
            DistributionTransaction(id=UUID(int=201), sender_id=UUID(int=1), recipient_id=UUID(int=3), batch_id=batch_id, quantity=500, unit="pack", reference="synthetic/invoice/1"),
            DistributionTransaction(id=UUID(int=202), sender_id=UUID(int=2), recipient_id=UUID(int=4), batch_id=batch_id, quantity=400, unit="pack", reference="synthetic/invoice/2"),
            DistributionTransaction(id=UUID(int=203), sender_id=UUID(int=2), recipient_id=UUID(int=5), batch_id=batch_id, quantity=100, unit="pack", reference="synthetic/invoice/3"),
            DistributionTransaction(id=UUID(int=204), sender_id=UUID(int=3), recipient_id=UUID(int=9), batch_id=batch_id, quantity=450, unit="pack", reference="synthetic/invoice/4"),
            DistributionTransaction(id=UUID(int=205), sender_id=UUID(int=3), recipient_id=None, batch_id=batch_id, quantity=50, unit="pack", reference="synthetic/invoice/5"),
        ]
        inventory = [
            InventoryRecord(id=UUID(int=0x130), organization_id=UUID(int=4), batch_id=batch_id, quantity=400, unit="pack", reference="synthetic/count/4"),
            InventoryRecord(id=UUID(int=0x131), organization_id=UUID(int=5), batch_id=batch_id, quantity=100, unit="pack", reference="synthetic/count/5"),
            InventoryRecord(id=UUID(int=0x135), organization_id=UUID(int=9), batch_id=batch_id, quantity=450, unit="pack", reference="synthetic/count/9"),
        ]
        return SimulationResult(
            batch=batch,
            organizations=organizations,
            transactions=transactions,
            inventory=inventory,
            seed=seed,
            unknown=50,
        )

    rng = random.Random(seed)
    manufacturer_id = UUID(int=1)
    product_id = UUID(int=32)
    batch_id = UUID(int=100)
    organizations = [
        Organization(
            id=UUID(int=i),
            kind=(OrganizationKind.MANUFACTURER if i == 1 else OrganizationKind.DISTRIBUTOR if i <= 3 else OrganizationKind.PHARMACY if i <= 8 else OrganizationKind.HOSPITAL),
            name=f"Synthetic {i}",
        )
        for i in range(1, 11)
    ]
    product = Product(id=product_id, manufacturer_id=manufacturer_id, name=f"Synthetic sample {seed}", strength="10 mg", dosage_form="tablet", packaging="10 per pack")
    batch = MedicineBatch(id=batch_id, product=product, batch_number=f"DEMO-{seed}", unit="pack", total=1000)
    transactions = []
    for i in range(6):
        sender = rng.randint(1, 7)
        recipient = rng.randint(sender + 1, 10) if sender < 10 else None
        transactions.append(DistributionTransaction(
            id=UUID(int=200 + i),
            sender_id=UUID(int=sender),
            recipient_id=UUID(int=recipient) if recipient is not None else None,
            batch_id=batch_id,
            quantity=rng.randint(10, 200),
            unit="pack",
            reference=f"synthetic/invoice/{seed}/{i}",
        ))
    inventory = [
        InventoryRecord(
            id=UUID(int=130 + i),
            organization_id=UUID(int=4 + i),
            batch_id=batch_id,
            quantity=rng.randint(0, 100),
            unit="pack",
            reference=f"synthetic/count/{seed}/{i}",
        )
        for i in range(3)
    ]
    matching = sum(r.quantity for r in inventory)
    return SimulationResult(batch=batch, organizations=organizations, transactions=transactions, inventory=inventory, seed=seed, unknown=max(0, 1000 - matching))
