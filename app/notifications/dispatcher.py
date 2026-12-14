from datetime import datetime, timezone
from threading import Lock

class MockDispatcher:
    def __init__(self): self._lock=Lock(); self._results={}
    def dispatch(self, job):
        if not job.approved: return {'job_id':str(job.job_id),'status':'REJECTED_NOT_AUTHORIZED','mode':'mock'}
        if job.mode!='mock': return {'job_id':str(job.job_id),'status':'LIVE_DELIVERY_DISABLED','mode':'mock'}
        with self._lock:
            if job.idempotency_key in self._results: return {**self._results[job.idempotency_key],'status':'DUPLICATE_SUPPRESSED'}
            result={'job_id':str(job.job_id),'status':'SIMULATED','mode':'mock','recipient_id':job.recipient_id,'event_type':job.event_type,'timestamp':datetime.now(timezone.utc).isoformat(),'provider_reference':None}
            self._results[job.idempotency_key]=result
            return result

dispatcher=MockDispatcher()
