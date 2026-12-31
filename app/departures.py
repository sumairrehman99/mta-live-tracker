import json
from datetime import datetime, timezone

from app.redis_client import redis_client


def get_departures(platforms):
    now = datetime.now(timezone.utc)
    departures = []

    for platform in platforms:
        saved = redis_client.get(f"arrivals:{platform}")

        if saved is None:
            continue

        for train in json.loads(saved)["arrivals"]:
            arrives_at = datetime.fromisoformat(train["arrival_time"])
            minutes_away = int((arrives_at - now).total_seconds() // 60)

            if minutes_away >= 0:
                departures.append({"route": train["route_id"], "minutes_away": minutes_away})

    return sorted(departures, key=lambda train: train["minutes_away"])