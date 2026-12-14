from datetime import datetime, timezone
from uuid import UUID
from fastapi.testclient import TestClient
from app.main import app
from app.schemas.models import Organization, OrganizationType, Transaction, TransactionType, InventoryRecord
from app.graph.builder import build_graph
from app.tracing.trace import trace_batch, backward_trace
from app.inventory.conservation import analyze_conservation
from app.simulation.generator import generate

client=TestClient(app)
def uid(n): return UUID(int=n)
def fixture():
    orgs=[Organization(organization_id=uid(i),name=f'Org {i}',organization_type=t) for i,t in [(1,OrganizationType.MANUFACTURER),(2,OrganizationType.DISTRIBUTOR),(3,OrganizationType.PHARMACY)]]
    ts=[Transaction(transaction_id=uid(11),sender_id=uid(1),receiver_id=uid(2),product_id='P1',batch_id='B1',manufacturer_id=uid(1),quantity=100,quantity_unit='STRIP',timestamp=datetime(2025,1,1,tzinfo=timezone.utc),evidence_references=['invoice:1']),Transaction(transaction_id=uid(12),sender_id=uid(2),receiver_id=uid(3),product_id='P1',batch_id='B1',manufacturer_id=uid(1),quantity=60,quantity_unit='STRIP',timestamp=datetime(2025,1,2,tzinfo=timezone.utc),evidence_references=['invoice:2'])]
    return orgs,ts

def test_multidigraph_preserves_parallel_transactions():
    orgs,ts=fixture(); duplicate=ts[0].model_copy(update={'transaction_id':uid(13),'invoice_reference':'another'})
    g,_=build_graph(orgs,ts+[duplicate]); assert g.number_of_edges()==3

def test_forward_and_backward_batch_tracing():
    orgs,ts=fixture(); result=trace_batch(orgs,ts,[],'P1','B1',uid(1))
    assert {x['organization_id'] for x in result['locations']}=={str(uid(2)),str(uid(3))}
    back=backward_trace(ts,uid(3),'P1','B1'); assert str(uid(1)) in back['upstream_organizations']

def test_other_batch_excluded():
    orgs,ts=fixture(); unrelated=ts[0].model_copy(update={'transaction_id':uid(14),'batch_id':'OTHER','receiver_id':uid(3)})
    result=trace_batch(orgs,ts+[unrelated],[],'P1','B1',uid(1))
    assert result['excluded_transaction_count']==1

def test_quantity_diagnostic():
    orgs,ts=fixture(); inv=[InventoryRecord(organization_id=uid(2),product_id='P1',batch_id='B1',quantity=40,quantity_unit='STRIP')]
    result=analyze_conservation(ts,inv,'P1','B1')
    distributor=next(x for x in result['organizations'] if x['organization_id']==str(uid(2)))
    assert distributor['unexplained_quantity']==0

def test_simulation_seed_reproducible():
    a=generate(seed=7,organization_count=8,batch_count=3,transaction_count=20)
    b=generate(seed=7,organization_count=8,batch_count=3,transaction_count=20)
    assert [x.transaction_id for x in a['transactions']]==[x.transaction_id for x in b['transactions']]

def test_health_and_mock_dispatch_safety():
    assert client.get('/health').json()['status']=='ok'
    payload={'job_id':str(uid(900)),'idempotency_key':'test-unauthorized','recipient_id':'synthetic:1','event_type':'RECALL','template':'approved-template','approved':False,'mode':'mock'}
    assert client.post('/internal/v1/notifications/dispatch',json=payload).json()['status']=='REJECTED_NOT_AUTHORIZED'
