import json

import requests

from app.redis_client import redis_client
from app.station_lookup import get_nearby_stops


SEARCH_URL = "https://geosearch.planninglabs.nyc/v2/autocomplete"
CACHE_SECONDS = 24 * 60 * 60

# People walk about 80 meters a minute, and streets are longer than a straight line
WALKING_SPEED = 80
STREET_FACTOR = 1.3


class PlaceSearchError(Exception):
    pass


def parse_places(data):
    places = []

    for feature in data["features"]:
        # The city service gives longitude first
        lon, lat = feature["geometry"]["coordinates"]

        places.append({
            "name": feature["properties"]["label"],
            "lat": lat,
            "lon": lon,
        })

    return places


def find_places(query):
    query = query.strip().lower()

    # One or two letters match too many places to be useful
    if len(query) < 3:
        return []

    key = f"suggestions:{query}"
    cached = redis_client.get(key)

    if cached is not None:
        return json.loads(cached)

    try:
        response = requests.get(SEARCH_URL, params={"text": query, "size": 6}, timeout=5)
        response.raise_for_status()
        places = parse_places(response.json())
    except requests.RequestException as e:
        raise PlaceSearchError(str(e)) from e

    redis_client.set(key, json.dumps(places), ex=CACHE_SECONDS)

    return places


def get_walking_minutes(meters):
    return max(1, round(meters * STREET_FACTOR / WALKING_SPEED))


def find_stations(lat, lon, radius=1200, limit=5):
    stations = []

    for stop in get_nearby_stops(lat, lon, radius):
        # Platforms end in N or S, so this keeps one entry per station
        if stop["stop_id"].endswith(("N", "S")):
            continue

        stations.append({
            "station_id": stop["stop_id"],
            "name": stop["stop_name"],
            "walking_minutes": get_walking_minutes(stop["distance"]),
        })

    return stations[:limit]