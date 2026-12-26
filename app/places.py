import json
from concurrent.futures import ThreadPoolExecutor

import requests

from app.redis_client import redis_client
from app.station_lookup import get_nearby_stops


# The city service knows addresses, Photon knows shops and restaurants
ADDRESS_URL = "https://geosearch.planninglabs.nyc/v2/autocomplete"
NAME_URL = "https://photon.komoot.io/api/"

# West, south, east and north edges of New York City
CITY_BOX = "-74.26,40.49,-73.70,40.92"
CACHE_SECONDS = 24 * 60 * 60

# People walk about 80 meters a minute, and streets are longer than a straight line
WALKING_SPEED = 80
STREET_FACTOR = 1.3


class PlaceSearchError(Exception):
    pass


def make_place(name, feature):
    # Both services give longitude first
    lon, lat = feature["geometry"]["coordinates"]
    return {"name": name, "lat": lat, "lon": lon}


def parse_places(data):
    return [
        make_place(feature["properties"]["label"], feature)
        for feature in data["features"]
    ]


def parse_named_places(data):
    places = []

    for feature in data["features"]:
        details = feature["properties"]

        # The box also covers part of New Jersey
        if "name" not in details or details.get("state") != "New York":
            continue

        street = " ".join(
            details[part] for part in ["housenumber", "street"] if part in details
        )
        area = details.get("district") or details.get("city")
        name = ", ".join(part for part in [details["name"], street, area] if part)
        places.append(make_place(name, feature))

    return places


def fetch(url, params):
    response = requests.get(
        url,
        params=params,
        headers={"User-Agent": "mta-live-tracker"},
        timeout=5,
    )
    response.raise_for_status()
    return response.json()


def search_addresses(query):
    return parse_places(fetch(ADDRESS_URL, {"text": query, "size": 5}))


def search_names(query):
    params = {"q": query, "limit": 8, "lang": "en", "bbox": CITY_BOX}
    return parse_named_places(fetch(NAME_URL, params))


def find_places(query):
    query = query.strip().lower()

    # One or two letters match too many places to be useful
    if len(query) < 3:
        return []

    key = f"place_search:{query}"
    cached = redis_client.get(key)

    if cached is not None:
        return json.loads(cached)

    # Addresses start with a number, so show those results first
    searches = [search_names, search_addresses]

    if query[0].isdigit():
        searches.reverse()

    places = []
    errors = []

    # Ask both services at once, so the slower one sets the wait
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(search, query) for search in searches]

    for result in results:
        try:
            places.extend(result.result()[:5])
        except requests.RequestException as e:
            errors.append(str(e))

    if len(errors) == len(searches):
        raise PlaceSearchError("; ".join(errors))

    # Keep a full answer only, so a short outage is not remembered all day
    if not errors:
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