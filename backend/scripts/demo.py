"""Exercise a fresh synthetic stack. Stop with inventory outstanding for human review."""

import os
import time

import httpx


def run():
    with httpx.Client(
        trust_env=False,
        base_url=os.getenv("CORE_URL", "http://127.0.0.1:8000") + "/api/v1/",
        timeout=30,
    ) as client:

        def request(path, data=None):
            r = client.request("GET" if data is None else "POST", path, json=data)
            r.raise_for_status()
            return r.json()

        token = request(
            "auth/login", dict(username="admin11", password=os.environ["DEMO_PASSWORD"])
        )
        client.headers["Authorization"] = "Bearer " + token["access_token"]
        summary = request("dashboard/summary")
        if not (summary["demo"] and summary["mock"]) or summary["recalls"]:
            raise RuntimeError("Requires a fresh demo database and mock services")
        decision = dict(reason="Synthetic drill only", reference="synthetic/drill/42")
        alert = request(
            "alerts/ingest",
            dict(mode="SYNTHETIC", source_url="https://example.invalid/synthetic"),
        )
        request(
            f"alerts/{alert['id']}/review", dict(decision, batch_id=alert["batch_id"])
        )
        case = request("recalls", dict(alert_id=alert["id"]))
        root = "recalls/" + case["id"] + "/"
        for action in ("review", "activate", "trace"):
            result = request(root + action, decision)
        for _ in range(60):
            job = request("jobs/" + result["id"])
            if job["state"] == "DONE":
                break
            if job["state"] == "FAILED":
                raise RuntimeError(job["error"])
            time.sleep(1)
        else:
            raise TimeoutError("Check worker")
        metrics = request(root + "reconciliation")
        if (
            metrics["confirmed"],
            metrics["potential"],
            metrics["unaccounted"],
            metrics["verified_withdrawal"],
        ) != (850, 100, 50, 0):
            raise RuntimeError("Unexpected inventory")
        print(root, metrics)


if __name__ == "__main__":
    run()
