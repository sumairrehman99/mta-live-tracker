from geopy.distance import geodesic

from app.places import find_stations, get_walking_minutes
from app.routing import WAIT_MINUTES, find_route, load_graph
from app.simulation import load_reliability, simulate_trip
from app.station_lookup import get_stop_name


# Names riders see on signs, where they differ from the timetable
ROUTE_NAMES = {
    "6X": "6 express",
    "7X": "7 express",
    "FS": "S",
    "GS": "S",
    "H": "S",
    "SI": "Staten Island Railway",
}

# Look further than the station list does, so places far from a station still work
SEARCH_RADIUS = 4000
MAX_STATIONS = 12

graph = load_graph()
reliability = load_reliability()

ride_minutes = {
    (ride["route"], ride["from"], ride["to"]): ride["minutes"]
    for rides in graph["rides"].values()
    for ride in rides
}


def get_options(leg):
    all_routes = {ride["route"] for ride in graph["rides"][leg["from"]]}
    results = {}

    for route in sorted(all_routes):
        # Search using only this line, with no changes allowed
        rides = {
            station: [ride for ride in station_rides if ride["route"] == route]
            for station, station_rides in graph["rides"].items()
        }
        result = find_route({"rides": rides, "transfers": {}}, leg["from"], leg["to"])

        if result:
            results[route] = result

    # A slightly slower train still wins if it comes first
    fastest = min(result["minutes"] for result in results.values())
    options = []

    for route, result in results.items():
        if result["minutes"] > fastest + WAIT_MINUTES:
            continue

        stations = result["legs"][0]["stations"]
        options.append({
            "route": route,
            "stations": stations,
            "rides": [
                (start, end, ride_minutes[route, start, end])
                for start, end in zip(stations, stations[1:])
            ],
        })

    return options


def get_change_minutes(legs):
    total = 0

    for leg, next_leg in zip(legs, legs[1:]):
        for transfer in graph["transfers"].get(leg["to"], []):
            if transfer["to"] == next_leg["from"]:
                total += transfer["minutes"]

    return total


def find_best_route(start, end):
    # Walking the whole way is the option to beat
    best = {"minutes": get_walking_minutes(geodesic(start, end).meters), "legs": []}
    end_stations = find_stations(*end, SEARCH_RADIUS, MAX_STATIONS)

    for first in find_stations(*start, SEARCH_RADIUS, MAX_STATIONS):
        for last in end_stations:
            route = find_route(graph, first["station_id"], last["station_id"])

            if route is None or not route["legs"]:
                continue

            total = first["walking_minutes"] + route["minutes"] + last["walking_minutes"]

            if total < best["minutes"]:
                best = {
                    "minutes": total,
                    "walk_to_station": first["walking_minutes"],
                    "walk_from_station": last["walking_minutes"],
                    "legs": route["legs"],
                }

    return best


def plan_trip(start, end):
    trip = find_best_route(start, end)

    if not trip["legs"]:
        return trip

    options = [get_options(leg) for leg in trip["legs"]]
    fixed_minutes = (
        trip["walk_to_station"]
        + trip["walk_from_station"]
        + get_change_minutes(trip["legs"])
    )

    trip.update(simulate_trip(reliability, options, fixed_minutes))
    trip["days_of_data"] = len(reliability["days"])
    trip["legs"] = [
        {
            "lines": sorted({ROUTE_NAMES.get(option["route"], option["route"]) for option in lines}),
            "from": get_stop_name(leg["from"]),
            "to": get_stop_name(leg["to"]),
            "stops": leg["stops"],
        }
        for leg, lines in zip(trip["legs"], options)
    ]

    return trip