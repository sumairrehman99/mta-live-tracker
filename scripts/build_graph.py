import json

import pandas as pd


HOUR = 60 * 60

# Skip connections that only a few unusual trains make
MIN_TRIPS = {"weekday": 20, "saturday": 15, "sunday": 15, "night": 8}

# A longer gap means the line stopped running, so it is not a wait
MAX_GAP_MINUTES = 60


def load_rows():
    # Read only the columns needed, because stop_times.txt is large
    trips = pd.read_csv(
        "data/trips.txt",
        usecols=["trip_id", "route_id", "service_id"],
        dtype=str,
    )
    stop_times = pd.read_csv(
        "data/stop_times.txt",
        usecols=["trip_id", "stop_id", "arrival_time", "departure_time", "stop_sequence"],
        dtype={"trip_id": str, "stop_id": str},
    )
    rows = stop_times.merge(trips, on="trip_id")

    # Platforms end in N or S, so removing that letter leaves the station
    rows["station"] = rows["stop_id"].str[:-1]
    rows["direction"] = rows["stop_id"].str[-1]
    rows["arrival"] = pd.to_timedelta(rows["arrival_time"]).dt.total_seconds()
    rows["departure"] = pd.to_timedelta(rows["departure_time"]).dt.total_seconds()

    # Put each stop next to the one after it on the same train
    rows = rows.sort_values(["trip_id", "stop_sequence"])
    rows["next_station"] = rows.groupby("trip_id")["station"].shift(-1)
    rows["next_arrival"] = rows.groupby("trip_id")["arrival"].shift(-1)
    rows = rows.dropna(subset=["next_station"])
    rows["minutes"] = (rows["next_arrival"] - rows["departure"]) / 60

    # Start the clock at 11 pm, so a night is not split at midnight
    rows["clock"] = (rows["departure"] + HOUR) % (24 * HOUR)

    return rows


def select_period(rows, period):
    is_night = rows["clock"] < 7 * HOUR

    if period == "night":
        return rows[is_night & rows["service_id"].str.contains("Weekday")]

    return rows[~is_night & rows["service_id"].str.contains(period.capitalize())]


def get_average_wait(clock):
    gaps = clock.sort_values().diff().dropna() / 60
    gaps = gaps[(gaps > 0) & (gaps <= MAX_GAP_MINUTES)]

    if gaps.empty:
        return MAX_GAP_MINUTES / 2

    # Riders are more likely to turn up during a long gap than a short one
    return (gaps ** 2).sum() / (2 * gaps.sum())


def build_rides(rows, period):
    connections = select_period(rows, period).groupby(
        ["station", "next_station", "route_id", "direction"]
    )
    rides = []

    for (station, next_station, route, direction), group in connections:
        if len(group) < MIN_TRIPS[period]:
            continue

        rides.append({
            "from": station,
            "to": next_station,
            "route": route,
            "direction": direction,
            "minutes": round(group["minutes"].median(), 1),
            "wait": round(get_average_wait(group["clock"]), 1),
        })

    return rides


def main():
    rows = load_rows()
    transfers = pd.read_csv("data/transfers.txt", dtype=str)

    graph = {
        "periods": {period: build_rides(rows, period) for period in MIN_TRIPS},
        "transfers": [
            {
                "from": row["from_stop_id"],
                "to": row["to_stop_id"],
                "minutes": round(int(row["min_transfer_time"]) / 60, 1),
            }
            for _, row in transfers.iterrows()
        ],
    }

    with open("data/graph.json", "w") as f:
        json.dump(graph, f)

    for period, rides in graph["periods"].items():
        stations = {ride["from"] for ride in rides} | {ride["to"] for ride in rides}
        print(f"{period}: {len(stations)} stations, {len(rides)} rides", flush=True)


if __name__ == "__main__":
    main()