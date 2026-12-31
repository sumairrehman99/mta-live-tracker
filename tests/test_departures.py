import json
from datetime import datetime, timedelta, timezone

from app import departures


def make_trains(route, minutes):
    now = datetime.now(timezone.utc)

    return json.dumps({
        "arrivals": [
            {
                "route_id": route,
                # 30 extra seconds, so the test does not land between two minutes
                "arrival_time": (now + timedelta(minutes=minute, seconds=30)).isoformat(),
            }
            for minute in minutes
        ]
    })


def test_joins_lines_and_skips_trains_that_left(monkeypatch):
    saved = {
        "arrivals:4:635N": make_trains("4", [-2, 3, 9]),
        "arrivals:5:635N": make_trains("5", [6]),
    }
    monkeypatch.setattr(departures, "redis_client", saved)

    result = departures.get_departures(["4:635N", "5:635N", "6:635N"])

    assert [(train["route"], train["minutes_away"]) for train in result] == [
        ("4", 3),
        ("5", 6),
        ("4", 9),
    ]