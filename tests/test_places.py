from app.places import find_stations, get_walking_minutes
from app.places import find_places, find_stations, get_walking_minutes, parse_places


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