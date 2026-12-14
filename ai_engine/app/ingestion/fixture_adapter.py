import json
from pathlib import Path

FIXTURE_DIRECTORY = Path(__file__).resolve().parents[3] / "data" / "regulatory"


def load_historical_fixture(fixture_id: str) -> dict:
    fixture_path = FIXTURE_DIRECTORY / f"{fixture_id}.json"
    if not fixture_path.exists():
        raise FileNotFoundError(f"Unknown regulatory fixture: {fixture_id}")
    with fixture_path.open("r", encoding="utf-8") as fixture:
        return json.load(fixture)
