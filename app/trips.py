from geopy.distance import geodesic

from app.places import find_stations, get_walking_minutes
from app.routing import find_route, load_graph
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

graph = load_graph()


def add_names(legs):
    return [
        {
            "route": ROUTE_NAMES.get(leg["route"], leg["route"]),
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

    end_stations = find_stations(*end)

    for first in find_stations(*start):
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