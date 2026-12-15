import json
from pathlib import Path

FIXTURE_DIRECTORY = Path(__file__).resolve().parents[2] / "data" / "regulatory"


def load_historical_fixture() -> dict:
    fixture_path = FIXTURE_DIRECTORY / "synthetic_alert.json"
    if not fixture_path.exists():
        raise FileNotFoundError("Synthetic regulatory fixture is missing")
    with fixture_path.open("r", encoding="utf-8") as fixture:
        return json.load(fixture)
