"""Exercise a fresh synthetic stack. Stop with inventory outstanding for human review."""

import argparse
import os
import time

import httpx


def run(real_services: bool = False):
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
        if (
            not summary["demo"]
            or summary["mock"] != (not real_services)
            or summary["recalls"]
        ):
            raise RuntimeError(
                "Requires a fresh demo database with the selected service mode"
            )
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
        graph = request(root + "graph")
        tasks = request(root + "tasks")
        if not graph["edges"] or tasks["total"] != 4 or metrics["total"] != 1000:
            raise RuntimeError("Expected a traced graph, four tasks and 1,000 packs")
        blocked = client.post(root + "submit", json=decision)
        if (
            blocked.status_code != 409
            or blocked.json()["message"] != "Unresolved inventory or evidence"
        ):
            raise RuntimeError("Unresolved inventory must block submission for closure")
        for _ in range(60):
            notifications = request("notifications")
            if notifications["total"] == 4 and all(
                item["demo"]
                and item["result"]
                and item["result"]["status"] == "SIMULATED"
                for item in notifications["items"]
            ):
                break
            time.sleep(1)
        else:
            raise RuntimeError("Expected four simulated notification records")
        print(root, metrics)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--real-services", action="store_true")
    run(real_services=parser.parse_args().real_services)
