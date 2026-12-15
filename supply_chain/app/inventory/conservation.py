from collections import defaultdict
from app.schemas.models import Transaction, InventoryRecord

def analyze_conservation(transactions: list[Transaction], inventory: list[InventoryRecord], product_id: str, batch_id: str) -> dict:
    groups=defaultdict(lambda:{'inbound':0,'outbound':0,'returned':0,'unknown_quantity_transactions':0,'units':set()})
    for tx in transactions:
        if tx.product_id!=product_id or tx.batch_id!=batch_id: continue
        g=groups[str(tx.receiver_id if tx.transaction_type.value=='RETURN' else tx.sender_id)]
        if tx.quantity is None: g['unknown_quantity_transactions']+=1; continue
        if tx.quantity_unit: g['units'].add(tx.quantity_unit)
        if tx.transaction_type.value=='SHIPMENT': groups[str(tx.receiver_id)]['inbound']+=tx.quantity; g['outbound']+=tx.quantity
        elif tx.transaction_type.value=='RETURN': groups[str(tx.sender_id)]['returned']+=tx.quantity
    stock=defaultdict(list)
    for r in inventory:
        if r.product_id==product_id and r.batch_id==batch_id: stock[str(r.organization_id)].append(r)
    results=[]
    for oid in sorted(set(groups)|set(stock)):
        g=groups[oid]; units=set(g['units'])|{r.quantity_unit for r in stock[oid] if r.quantity_unit}
        if len(units)>1: discrepancy=None; reason='INCOMPATIBLE_UNITS'
        elif any(r.quantity is None for r in stock[oid]) or g['unknown_quantity_transactions']: discrepancy=None; reason='INCOMPLETE_QUANTITY_EVIDENCE'
        else:
            current=sum(r.quantity for r in stock[oid])
            discrepancy=g['inbound']+g['returned']-g['outbound']-current
            reason='UNEXPLAINED_QUANTITY' if discrepancy>0 else ('MOVEMENT_OVERAGE' if discrepancy<0 else 'BALANCED')
        results.append({'organization_id':oid,'inbound_quantity':g['inbound'],'outbound_quantity':g['outbound'],'returned_quantity':g['returned'],'recorded_current_stock':sum(r.quantity for r in stock[oid] if r.quantity is not None) if stock[oid] else None,'quantity_unit':next(iter(units)) if len(units)==1 else None,'unexplained_quantity':discrepancy,'status':reason})
    return {'product_id':product_id,'batch_id':batch_id,'organizations':results,'discrepancy_count':sum(x['status'] not in {'BALANCED'} for x in results),'note':'Movement totals are organization-level diagnostics, not authoritative inventory reconciliation.'}
