from datetime import datetime

import pytz
from google.transit import gtfs_realtime_pb2

from app.parser import extract_arrivals


ny_tz = pytz.timezone("America/New_York")


def make_feed():
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.header.gtfs_realtime_version = "2.0"
    return feed


def add_trip(feed, route_id, trip_id, stops):
    entity = feed.entity.add()
    entity.id = trip_id
    entity.trip_update.trip.route_id = route_id
    entity.trip_update.trip.trip_id = trip_id

    for stop_id, arrival, departure in stops:
        update = entity.trip_update.stop_time_update.add()
        update.stop_id = stop_id

        if arrival is not None:
            update.arrival.time = arrival

        if departure is not None:
            update.departure.time = departure


def test_empty_feed_returns_no_arrivals():
    feed = make_feed()

    assert extract_arrivals(feed) == []


def test_arrival_time_is_used():
    feed = make_feed()
    add_trip(feed, "A", "trip_1", [("A27N", 1767225600, None)])

    arrivals = extract_arrivals(feed)

    assert len(arrivals) == 1
    assert arrivals[0]["route_id"] == "A"
    assert arrivals[0]["trip_id"] == "trip_1"
    assert arrivals[0]["stop_id"] == "A27N"


def test_departure_used_when_no_arrival():
    feed = make_feed()
    add_trip(feed, "L", "trip_2", [("L08S", None, 1767225600)])

    arrivals = extract_arrivals(feed)

    assert len(arrivals) == 1
    assert arrivals[0]["stop_id"] == "L08S"


def test_stop_without_times_is_skipped():
    feed = make_feed()
    add_trip(feed, "G", "trip_3", [
        ("G22N", 1767225600, None),
        ("G24N", None, None),
    ])

    arrivals = extract_arrivals(feed)

    assert len(arrivals) == 1
    assert arrivals[0]["stop_id"] == "G22N"


def test_entity_without_trip_update_is_skipped():
    feed = make_feed()

    # A vehicle position update, not a trip update
    entity = feed.entity.add()
    entity.id = "vehicle_1"
    entity.vehicle.trip.trip_id = "trip_4"

    assert extract_arrivals(feed) == []


def test_multiple_trips_and_stops():
    feed = make_feed()
    add_trip(feed, "1", "trip_5", [
        ("101N", 1767225600, None),
        ("103N", 1767225720, None),
    ])
    add_trip(feed, "7", "trip_6", [("701S", 1767225600, None)])

    arrivals = extract_arrivals(feed)

    assert len(arrivals) == 3
    assert [a["route_id"] for a in arrivals] == ["1", "1", "7"]


def test_arrival_time_is_new_york_time():
    feed = make_feed()

    # 2026-01-01 00:00 UTC is 2025-12-31 19:00 in New York
    add_trip(feed, "A", "trip_7", [("A27N", 1767225600, None)])

    arrivals = extract_arrivals(feed)
    arrival_time = datetime.fromisoformat(arrivals[0]["arrival_time"])

    assert arrival_time.utcoffset().total_seconds() == -5 * 3600
    assert arrival_time.hour == 19