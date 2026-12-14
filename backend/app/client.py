import logging
import os
import time

import httpx
from pydantic import ValidationError

from . import config as cfg
from . import contracts as c
from .scenario import scenario


class Unavailable(Exception):
    pass


def base(ai):
    url = os.getenv("AI_URL" if ai else "SUPPLY_URL")
    if not url or not os.getenv("INTERNAL_TOKEN"):
        raise Unavailable("Service configuration missing")
    return url.rstrip("/")


def ready():
    if not cfg.mock:
        for ai in [True, False]:
            try:
                httpx.get(
                    base(ai) + "/health", trust_env=False, timeout=cfg.timeout
                ).raise_for_status()
            except httpx.HTTPError:
                raise Unavailable("Health check failed") from None


def call(path: str, payload: c.Model, correlation) -> c.Model:
    inp, out = c.internal[path]
    request = inp.model_validate(payload)
    if cfg.mock:
        a, b = scenario()[path]
        if isinstance(request, c.Extract):
            b.records[0].document_id = request.document_id
            if request.sha256 != a.sha256:
                b.records[0].fields = [
                    c.ExtractedField(
                        name="mock",
                        original="Synthetic preview only",
                        normalized=None,
                        confidence=0,
                        reference="mock/preview",
                    )
                ]
        elif isinstance(request, c.NotificationJob):
            b.job_id = request.id
        elif isinstance(request, c.Resolve):
            if request.alert != a.alert:
                raise Unavailable("Unknown mock alert")
        elif isinstance(request, c.Build) and not isinstance(
            request, c.SimulationResult
        ):
            if request.batch != a.batch:
                raise Unavailable("Unsupported demo batch")
        elif request != a:
            raise Unavailable("Unsupported mock request")
        return out.model_validate(b.model_dump())
    url = (
        base(path.split("/")[0] in ["alerts", "documents", "entities"])
        + "/internal/v1/"
        + path
    )
    headers = {
        "Authorization": "Bearer " + os.environ["INTERNAL_TOKEN"],
        "X-Correlation-ID": str(correlation),
    }
    for attempt in range(1 if path == "notifications/dispatch" else 3):
        try:
            r = httpx.post(
                url,
                json=request.model_dump(mode="json"),
                headers=headers,
                trust_env=False,
                timeout=cfg.timeout,
            )
            r.raise_for_status()
            return out.model_validate_json(r.content, strict=True)
        except (httpx.TimeoutException, httpx.NetworkError):
            time.sleep(0.05 * (attempt + 1))
        except (httpx.HTTPError, ValidationError):
            break
    logging.getLogger(__name__).warning(
        "integration_failed path=%s correlation=%s", path, correlation
    )
    raise Unavailable("Integration request failed")
