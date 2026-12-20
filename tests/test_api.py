from datetime import datetime, timedelta

import pytz

from api.main import calculate_minutes_away


ny_tz = pytz.timezone("America/New_York")


def test_minutes_away_for_future_arrival():
    arrival = datetime.now(ny_tz) + timedelta(minutes=10, seconds=30)

    assert calculate_minutes_away(arrival.isoformat()) == 10


def test_past_arrival_is_negative():
    arrival = datetime.now(ny_tz) - timedelta(minutes=5)

    assert calculate_minutes_away(arrival.isoformat()) < 0


def test_time_without_timezone_is_treated_as_new_york():
    arrival = datetime.now(ny_tz).replace(tzinfo=None) + timedelta(minutes=10, seconds=30)

    assert calculate_minutes_away(arrival.isoformat()) == 10