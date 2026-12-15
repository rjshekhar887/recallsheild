from collections import defaultdict, deque
from uuid import UUID
import networkx as nx
from app.schemas.models import Transaction, MatchClassification, AffectedStatus, InventoryRecord


def _batch_match(tx: dict, product: str, batch: str, manufacturer: str | None) -> str:
    if tx.get('product_id') != product: return 'EXCLUDED'
    if tx.get('batch_id') != batch: return 'UNRESOLVED' if not tx.get('batch_id') else 'EXCLUDED'
    if manufacturer and tx.get('manufacturer_id') and str(tx['manufacturer_id']) != manufacturer: return 'EXCLUDED'
    c=tx.get('match_classification','CONFIRMED')
    return c if c in {'CONFIRMED','SUSPECTED','UNRESOLVED'} else 'UNRESOLVED'

def trace_batch(organizations, transactions: list[Transaction], inventory: list[InventoryRecord], product_id: str, batch_id: str, manufacturer_id: UUID | None=None) -> dict:
    from app.graph.builder import build_graph
    graph,build_stats=build_graph(organizations,transactions)
    manufacturer=str(manufacturer_id) if manufacturer_id else None
    # Filter by batch evidence before traversal; graph connectivity alone never establishes identity.
    eligible=nx.MultiDiGraph(); eligible.add_nodes_from(graph.nodes(data=True))
    edge_class={}
    for u,v,k,d in graph.edges(keys=True,data=True):
        cls=_batch_match(d,product_id,batch_id,manufacturer)
        if cls!='EXCLUDED': eligible.add_edge(u,v,key=k,**d); edge_class[k]=cls
    roots=set()
    for n,d in eligible.nodes(data=True):
        if d.get('organization_type')=='MANUFACTURER' and (manufacturer is None or n==manufacturer): roots.add(n)
    if not roots:
        roots={u for u,v,k,d in eligible.edges(keys=True,data=True) if d.get('transaction_type')=='SHIPMENT' and (not d.get('batch_id') or d.get('batch_id')==batch_id)}
    queue=deque((r,[r],[], 'CONFIRMED') for r in sorted(roots)); best={}; paths=[]
    while queue:
        node,path_nodes,path_edges,state=queue.popleft()
        for _,v,k,d in eligible.out_edges(node,keys=True,data=True):
            cls=edge_class[k]
            next_state='CONFIRMED' if state=='CONFIRMED' and cls=='CONFIRMED' and d.get('evidence_references') else 'SUSPECTED'
            if v in path_nodes: continue
            np=path_nodes+[v]; ne=path_edges+[str(k)]
            rank=0 if next_state=='CONFIRMED' else 1
            if v not in best or rank<best[v][0]: best[v]=(rank,next_state,np,ne)
            paths.append({'organization_id':v,'transaction_ids':ne,'organization_path':np,'classification':next_state})
            if len(np)<=eligible.number_of_nodes(): queue.append((v,np,ne,next_state))
    locations=[]
    for n,(rank,state,pn,pe) in best.items():
        if n in roots: continue
        locations.append({'organization_id':n,'organization_name':eligible.nodes[n].get('name'),'affected_status':'CONFIRMED_AFFECTED' if state=='CONFIRMED' else 'POTENTIALLY_AFFECTED','supporting_transaction_ids':pe,'supporting_path':pn,'review_recommendations':[] if state=='CONFIRMED' else ['Verify batch identity and source evidence']})
    for inv in inventory:
        if inv.product_id!=product_id: continue
        oid=str(inv.organization_id)
        if inv.batch_id==batch_id and oid not in best and inv.match_classification==MatchClassification.CONFIRMED:
            locations.append({'organization_id':oid,'organization_name':eligible.nodes.get(oid,{}).get('name'),'affected_status':'CONFIRMED_AFFECTED','supporting_transaction_ids':[],'supporting_path':[oid],'review_recommendations':['Verify inventory provenance; no graph path supplied']})
        elif inv.batch_id is None or inv.match_classification!=MatchClassification.CONFIRMED:
            locations.append({'organization_id':oid,'organization_name':eligible.nodes.get(oid,{}).get('name'),'affected_status':'UNRESOLVED','supporting_transaction_ids':[],'supporting_path':[oid],'review_recommendations':['Verify batch number against original packaging']})
    return {'product_id':product_id,'batch_id':batch_id,'locations':locations,'paths':paths,'excluded_transaction_count':sum(_batch_match(t.model_dump(mode='json'),product_id,batch_id,manufacturer)=='EXCLUDED' for t in transactions),'graph_statistics':build_stats}

def backward_trace(transactions: list[Transaction], organization_id: UUID, product_id: str, batch_id: str) -> dict:
    from app.graph.builder import build_graph
    # Minimal graph from transactions; upstream walk is cycle-safe and batch-filtered.
    orgs=[]
    graph,_=build_graph(orgs,transactions); target=str(organization_id); q=deque([(target,[target],[])]); seen={target}; paths=[]
    while q:
        node,nodes,edges=q.popleft()
        for u,_,k,d in graph.in_edges(node,keys=True,data=True):
            if d.get('product_id')!=product_id or d.get('batch_id')!=batch_id: continue
            if u in nodes: continue
            nn=nodes+[u]; ee=edges+[str(k)]; paths.append({'origin_organization_id':u,'organization_path':list(reversed(nn)),'transaction_ids':list(reversed(ee))})
            if u not in seen: seen.add(u); q.append((u,nn,ee))
    return {'target_organization_id':target,'upstream_organizations':sorted(seen-{target}),'paths':paths,'origin_unresolved':not bool(paths)}
