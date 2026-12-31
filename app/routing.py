import heapq
import json


# Used when a ride has no average wait of its own
WAIT_MINUTES = 4


def group_by_start(items):
    groups = {}

    for item in items:
        groups.setdefault(item["from"], []).append(item)

    return groups


def load_graphs():
    with open("data/graph.json") as f:
        data = json.load(f)

    transfers = group_by_start(data["transfers"])

    # One map each for weekdays, Saturdays, Sundays and nights
    return {
        period: {"rides": group_by_start(rides), "transfers": transfers}
        for period, rides in data["periods"].items()
    }


def get_moves(graph, station, route):
    moves = []

    for ride in graph["rides"].get(station, []):
        # An empty route means the rider is on the platform
        if route == "":
            minutes = ride["minutes"] + ride.get("wait", WAIT_MINUTES)
        elif route == ride["route"]:
            minutes = ride["minutes"]
        else:
            continue

        moves.append((ride["to"], ride["route"], minutes))

    for transfer in graph["transfers"].get(station, []):
        moves.append((transfer["to"], "", transfer["minutes"]))

    return moves


def build_legs(previous, state):
    path = [state]

    while state in previous:
        state = previous[state]
        path.append(state)

    path.reverse()
    legs = []

    for (station, old_route), (next_station, route) in zip(path, path[1:]):
        if route == "":
            continue

        if route == old_route:
            legs[-1]["to"] = next_station
            legs[-1]["stops"] += 1
            legs[-1]["stations"].append(next_station)
        else:
            legs.append({
                "route": route,
                "from": station,
                "to": next_station,
                "stops": 1,
                "stations": [station, next_station],
            })

    return legs


def find_route(graph, start, end):
    first = (start, "")
    best_times = {first: 0}
    previous = {}
    queue = [(0, first)]

    while queue:
        minutes, state = heapq.heappop(queue)
        station, route = state

        if station == end:
            return {
                "minutes": round(minutes),
                "legs": build_legs(previous, state),
            }

        # A faster way here was already found
        if minutes > best_times[state]:
            continue

        for next_station, next_route, extra in get_moves(graph, station, route):
            next_state = (next_station, next_route)
            total = minutes + extra

            if total < best_times.get(next_state, float("inf")):
                best_times[next_state] = total
                previous[next_state] = state
                heapq.heappush(queue, (total, next_state))

    return None