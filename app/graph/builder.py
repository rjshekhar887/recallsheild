from collections import Counter
from hashlib import sha256
import json
import networkx as nx
from app.schemas.models import Organization, Transaction

class GraphBuildError(ValueError): pass

def transaction_fingerprint(tx: Transaction) -> str:
    return sha256(json.dumps({'sender':str(tx.sender_id),'receiver':str(tx.receiver_id),'product':tx.product_id,'batch':tx.batch_id,'qty':tx.quantity,'unit':tx.quantity_unit,'type':tx.transaction_type.value,'time':tx.timestamp.isoformat(),'invoice':tx.invoice_reference,'line':tx.line_item_reference},sort_keys=True).encode()).hexdigest()

def build_graph(organizations: list[Organization], transactions: list[Transaction]) -> tuple[nx.MultiDiGraph, dict]:
    graph=nx.MultiDiGraph(); warnings=[]; duplicate_ids=[]; fingerprints=Counter(); seen_ids=set()
    for org in organizations:
        oid=str(org.organization_id)
        if oid in graph: warnings.append(f'duplicate organization: {oid}')
        graph.add_node(oid, **org.model_dump(mode='json'))
    for tx in transactions:
        tid=str(tx.transaction_id)
        if tid in seen_ids:
            duplicate_ids.append(tid); continue
        seen_ids.add(tid)
        fingerprints[transaction_fingerprint(tx)] += 1
        sender,receiver=str(tx.sender_id),str(tx.receiver_id)
        if sender not in graph:
            warnings.append(f'missing sender organization: {sender}')
            graph.add_node(sender, organization_id=sender, name='Unknown sender', organization_type='UNKNOWN_DESTINATION', source_references=[])
        if receiver not in graph:
            warnings.append(f'unknown destination represented: {receiver}')
            graph.add_node(receiver, organization_id=receiver, name='Unknown destination', organization_type='UNKNOWN_DESTINATION', source_references=[])
        if tx.quantity is None: warnings.append(f'quantity missing: {tid}')
        if not tx.evidence_references: warnings.append(f'evidence missing: {tid}')
        graph.add_edge(sender,receiver,key=tid,**tx.model_dump(mode='json'))
    possible_duplicates=[fp for fp,n in fingerprints.items() if n>1]
    stats={'node_count':graph.number_of_nodes(),'edge_count':graph.number_of_edges(),'organization_types':dict(Counter(d.get('organization_type','UNKNOWN') for _,d in graph.nodes(data=True))),'duplicate_transaction_ids':duplicate_ids,'possible_duplicate_fingerprints':len(possible_duplicates),'evidence_gap_count':sum('missing' in w or 'unknown' in w for w in warnings),'warnings':warnings}
    return graph,stats

def serialize_graph(graph: nx.MultiDiGraph) -> dict:
    nodes=[{'data':{'id':n,'label':d.get('name',n),'organization_type':d.get('organization_type'),'metadata':d.get('metadata',{})}} for n,d in graph.nodes(data=True)]
    edges=[]
    for u,v,k,d in graph.edges(keys=True,data=True):
        edges.append({'data':{'id':str(k),'source':u,'target':v,'transaction_type':d.get('transaction_type'),'quantity':d.get('quantity'),'quantity_unit':d.get('quantity_unit'),'batch_id':d.get('batch_id'),'product_id':d.get('product_id'),'evidence_references':d.get('evidence_references',[]),'match_classification':d.get('match_classification')}})
    return {'nodes':nodes,'edges':edges}
