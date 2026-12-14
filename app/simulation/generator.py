import random
from uuid import UUID
from datetime import datetime, timedelta, timezone
from app.schemas.models import Organization, OrganizationType, Transaction, TransactionType, MatchClassification, InventoryRecord

def generate(seed=42, organization_count=10, batch_count=10, transaction_count=40, missing_record_rate=.05, duplicate_record_rate=.03):
    rng=random.Random(seed); ids=[UUID(int=i+1) for i in range(organization_count)]
    types=[OrganizationType.MANUFACTURER,OrganizationType.DISTRIBUTOR,OrganizationType.PHARMACY,OrganizationType.HOSPITAL]
    orgs=[Organization(organization_id=x,name=f'SYNTHETIC-{types[min(i,len(types)-1)].value}-{i+1}',organization_type=types[min(i,len(types)-1)],source_references=['synthetic:seeded']) for i,x in enumerate(ids)]
    txs=[]; truth=[]; base=datetime(2025,1,1,tzinfo=timezone.utc)
    for i in range(transaction_count):
        src=rng.randrange(0, max(1,organization_count-1)); dst=rng.randrange(src+1,organization_count)
        batch=f'BATCH-{rng.randrange(batch_count):04d}'; qty=rng.randint(10,500); tid=UUID(int=10000+i)
        tx=Transaction(transaction_id=tid,sender_id=ids[src],receiver_id=ids[dst],product_id=f'PRODUCT-{rng.randrange(3)}',batch_id=batch,manufacturer_id=ids[0],quantity=qty,quantity_unit='STRIP',timestamp=base+timedelta(days=i),invoice_reference=f'SYN-INV-{i}',line_item_reference='1',evidence_references=[f'synthetic:invoice:{i}'],match_classification=MatchClassification.CONFIRMED)
        if rng.random()>=missing_record_rate: txs.append(tx)
        truth.append({'transaction_id':str(tid),'batch_id':batch,'product_id':tx.product_id,'sender_id':str(ids[src]),'receiver_id':str(ids[dst]),'quantity':qty})
        if rng.random()<duplicate_record_rate: txs.append(tx.model_copy(update={'transaction_id':UUID(int=20000+i)}))
    return {'organizations':orgs,'transactions':txs,'inventory':[],'ground_truth':truth,'synthetic':True,'seed':seed}
