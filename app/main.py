from fastapi import FastAPI, HTTPException
from app.schemas.models import GraphBuildRequest, TraceRequest, NotificationJob, SimulationRequest
from app.graph.builder import build_graph, serialize_graph
from app.tracing.trace import trace_batch, backward_trace
from app.inventory.conservation import analyze_conservation
from app.notifications.dispatcher import dispatcher
from app.simulation.generator import generate

app=FastAPI(title='RecallShield Supply Chain Intelligence Engine',version='0.1.0')
@app.get('/health')
def health(): return {'status':'ok','service':'supply-chain'}
@app.get('/ready')
def ready(): return {'status':'ready','dependencies':{'graph_engine':'available','notification_mode':'mock'}}
@app.post('/internal/v1/graph/build')
def graph_build(req: GraphBuildRequest):
    try:
        graph,stats=build_graph(req.organizations,req.transactions)
        return {'status':'success','graph':serialize_graph(graph),'statistics':stats}
    except Exception as e: raise HTTPException(422,detail=str(e))
@app.post('/internal/v1/recalls/trace')
def trace(req: TraceRequest):
    try:
        result=trace_batch(req.organizations,req.transactions,req.inventory,req.product_id,req.batch_id,req.manufacturer_id)
        result['quantity_analysis']=analyze_conservation(req.transactions,req.inventory,req.product_id,req.batch_id)
        return result
    except Exception as e: raise HTTPException(422,detail=str(e))
@app.post('/internal/v1/recalls/trace/backward')
def backward(req: TraceRequest):
    target=req.organizations[-1].organization_id if req.organizations else None
    if target is None: raise HTTPException(422,detail='at least one organization is required')
    return backward_trace(req.transactions,target,req.product_id,req.batch_id)
@app.post('/internal/v1/notifications/dispatch')
def notify(job: NotificationJob): return dispatcher.dispatch(job)
@app.post('/internal/v1/simulations/run')
def simulate(req: SimulationRequest):
    data=generate(req.random_seed,req.organization_count,req.batch_count,req.transaction_count,req.missing_record_rate,req.duplicate_record_rate)
    graph,stats=build_graph(data['organizations'],data['transactions'])
    return {'synthetic':True,'seed':req.random_seed,'organizations':[x.model_dump(mode='json') for x in data['organizations']],'transactions':[x.model_dump(mode='json') for x in data['transactions']],'ground_truth':data['ground_truth'],'graph':serialize_graph(graph),'statistics':stats,'evaluation':{'status':'ground_truth_generated','baseline':'Exact product and batch equality; comparative metrics not yet computed'}}
