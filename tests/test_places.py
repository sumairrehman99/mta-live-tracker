from app.places import (
    find_places,
    find_stations,
    get_walking_minutes,
    parse_named_places,
    parse_places,
)

def test_walking_minutes():
    assert get_walking_minutes(800) == 13
    assert get_walking_minutes(10) == 1


def test_finds_the_closest_station_first():
    # Just outside Grand Central
    stations = find_stations(40.7527, -73.9772)

    assert stations[0]["name"] == "Grand Central-42 St"


def test_each_station_is_listed_once():
    stations = find_stations(40.7527, -73.9772)
    station_ids = [station["station_id"] for station in stations]

    assert len(station_ids) == len(set(station_ids))
    assert not any(station_id.endswith(("N", "S")) for station_id in station_ids)


def test_no_stations_in_the_ocean():
    assert find_stations(40.40, -73.80) == []

def test_reads_places_from_the_city_service():
    data = {
        "features": [
            {
                "geometry": {"coordinates": [-73.9772, 40.7527]},
                "properties": {"label": "GRAND CENTRAL TERMINAL, New York, NY, USA"},
            }
        ]
    }

    assert parse_places(data) == [
        {"name": "GRAND CENTRAL TERMINAL, New York, NY, USA", "lat": 40.7527, "lon": -73.9772}
    ]


def test_short_searches_are_skipped():
    assert find_places("gr") == []

def make_shop(name, state):
    return {
        "geometry": {"coordinates": [-73.9874, 40.7223]},
        "properties": {
            "name": name,
            "housenumber": "205",
            "street": "East Houston Street",
            "district": "Manhattan",
            "state": state,
        },
    }


def test_finds_shops_by_name_in_new_york_only():
    data = {"features": [make_shop("Katz's", "New York"), make_shop("Diner", "New Jersey")]}

    assert parse_named_places(data) == [
        {"name": "Katz's, 205 East Houston Street, Manhattan", "lat": 40.7223, "lon": -73.9874}
    ]