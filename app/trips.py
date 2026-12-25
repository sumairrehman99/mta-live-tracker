from geopy.distance import geodesic

from app.places import find_stations, get_walking_minutes
from app.routing import WAIT_MINUTES, find_route, load_graph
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


def get_lines(leg):
    all_routes = {ride["route"] for ride in graph["rides"][leg["from"]]}
    times = {}

    for route in all_routes:
        # Search using only this line, with no changes allowed
        rides = {
            station: [ride for ride in station_rides if ride["route"] == route]
            for station, station_rides in graph["rides"].items()
        }
        result = find_route({"rides": rides, "transfers": {}}, leg["from"], leg["to"])

        if result:
            times[route] = result["minutes"]

    # A slightly slower train still wins if it comes first
    fastest = min(times.values())
    lines = [route for route in times if times[route] <= fastest + WAIT_MINUTES]

    return sorted({ROUTE_NAMES.get(route, route) for route in lines})


def add_names(legs):
    return [
        {
            "lines": get_lines(leg),
            "from": get_stop_name(leg["from"]),
            "to": get_stop_name(leg["to"]),
            "stops": leg["stops"],
        }
        for leg in legs
    ]


def plan_trip(start, end):
    # Walking the whole way is the option to beat
    walking_minutes = get_walking_minutes(geodesic(start, end).meters)
    best = {"minutes": walking_minutes, "legs": []}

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
                    "legs": add_names(route["legs"]),
                }

    return best