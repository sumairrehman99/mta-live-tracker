import json
import time
from datetime import datetime
from typing import Literal

import pytz
import requests
from fastapi import FastAPI, HTTPException

from app.alerts import get_alerts
from app.redis_client import redis_client
from app.station_lookup import get_nearby_stops
from app.places import PlaceSearchError, find_places, find_stations
from app.trips import plan_trip
from app.departures import get_departures


app = FastAPI()

ny_tz = pytz.timezone("America/New_York")


@app.get("/")
def home():
    return {"status": "ok"}


def calculate_minutes_away(arrival_time_string):
    arrival_time = datetime.fromisoformat(arrival_time_string)

    if arrival_time.tzinfo is None:
        arrival_time = ny_tz.localize(arrival_time)

    now = datetime.now(ny_tz)

    return int((arrival_time - now).total_seconds() // 60)


@app.get("/arrivals")
def get_arrivals(route: str, stop_id: str):
    start_time = time.perf_counter()
    key = f"arrivals:{route}:{stop_id}"

    redis_start = time.perf_counter()
    data = redis_client.get(key)
    redis_ms = (time.perf_counter() - redis_start) * 1000

    if data is None:
        return {"message": "No arrivals found"}

    data = json.loads(data)

    arrivals = []
    for arrival in data["arrivals"]:
        minutes_away = calculate_minutes_away(arrival["arrival_time"])
        if minutes_away < 0:
            continue
        arrival["minutes_away"] = minutes_away
        arrivals.append(arrival)

    data["arrivals"] = sorted(arrivals, key=lambda x: x["minutes_away"])

    total_ms = (time.perf_counter() - start_time) * 1000
    data["latency_ms"] = round(total_ms, 2)
    data["redis_latency_ms"] = round(redis_ms, 2)

    return data


@app.get("/nearby_arrivals")
def get_nearby_arrivals(lat: float, lon: float, radius: int = 1500):
    nearby_stops = get_nearby_stops(lat, lon, radius)

    results = []

    for stop in nearby_stops:
        stop_id = stop["stop_id"]

        keys = redis_client.scan_iter(match=f"arrivals:*:{stop_id}")

        for key in keys:
            redis_value = redis_client.get(key)

            if redis_value is None:
                continue

            data = json.loads(redis_value)

            for arrival in data["arrivals"]:
                minutes_away = calculate_minutes_away(arrival["arrival_time"])

                if minutes_away < 0:
                    continue

                results.append({
                    "route_id": data["route_id"],
                    "stop_id": stop_id,
                    "stop_name": stop["stop_name"],
                    "direction": "Northbound" if stop_id.endswith("N") else "Southbound",
                    "minutes_away": minutes_away,
                    "arrival_time": arrival["arrival_time"],
                    "distance": stop["distance"],
                })

    return {
        "lat": lat,
        "lon": lon,
        "arrivals": sorted(
            results,
            key=lambda x: (x["distance"], x["minutes_away"])
        )
    }


@app.get("/alerts")
def get_service_alerts(route: str = None):
    try:
        alerts = get_alerts()
    except requests.RequestException:
        raise HTTPException(status_code=502, detail="Could not reach the MTA alerts feed")

    if route:
        # Express trains such as the 6X share alerts with their main line
        route = route.removesuffix("X")
        alerts = [alert for alert in alerts if route in alert["routes"]]

    return {"alerts": alerts}


@app.get("/places")
def get_places(query: str):
    try:
        return {"places": find_places(query)}
    except PlaceSearchError:
        raise HTTPException(status_code=502, detail="Place search is unavailable")


@app.get("/stations")
def get_stations(lat: float, lon: float):
    return {"stations": find_stations(lat, lon)}

@app.get("/trip")
def get_trip(
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    period: Literal["weekday", "saturday", "sunday", "night"] = None,
):
    return plan_trip((start_lat, start_lon), (end_lat, end_lon), period)

@app.get("/departures")
def get_live_departures(platforms: str):
    return {"departures": get_departures(platforms.split(","))}