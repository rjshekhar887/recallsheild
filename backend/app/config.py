import os

from fastapi import HTTPException

demo = os.getenv("DEMO_MODE") == "true"
mock = os.getenv("MOCK_SERVICES") == "true"
secret = os.environ["JWT_SECRET"]
timeout = float(os.getenv("TIMEOUT_SECONDS", "8"))
limit = int(os.getenv("MAX_BYTES", "5242880"))
hours = int(os.getenv("TASK_HOURS", "24"))
if len(secret) < 32 or (mock and not demo) or min(timeout, hours, limit) <= 0:
    raise RuntimeError("Unsafe backend configuration")


def require(ok, detail="Conflict", code=409):
    if not ok:
        raise HTTPException(code, detail)
