import json

import pandas as pd


MIN_TRIPS = 20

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
transfers = pd.read_csv("data/transfers.txt", dtype=str)

# Keep weekday trains between 7 am and 9 pm
weekday_trips = trips[trips["service_id"].str.contains("Weekday")]
rows = stop_times.merge(weekday_trips, on="trip_id")
rows = rows[rows["departure_time"].between("07:00:00", "21:00:00")]

# Platforms end in N or S, so removing that letter leaves the station
rows["station"] = rows["stop_id"].str[:-1]
rows["arrival"] = pd.to_timedelta(rows["arrival_time"])
rows["departure"] = pd.to_timedelta(rows["departure_time"])

# Put each stop next to the one after it on the same train
rows = rows.sort_values(["trip_id", "stop_sequence"])
rows["next_station"] = rows.groupby("trip_id")["station"].shift(-1)
rows["next_arrival"] = rows.groupby("trip_id")["arrival"].shift(-1)
rows = rows.dropna(subset=["next_station"])
rows["minutes"] = (rows["next_arrival"] - rows["departure"]).dt.total_seconds() / 60

rides = (
    rows.groupby(["station", "next_station", "route_id"])["minutes"]
    .agg(["median", "count"])
    .reset_index()
)

# Skip connections that only a few unusual trains make
rides = rides[rides["count"] >= MIN_TRIPS]

graph = {
    "rides": [
        {
            "from": row["station"],
            "to": row["next_station"],
            "route": row["route_id"],
            "minutes": round(row["median"], 1),
        }
        for _, row in rides.iterrows()
    ],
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

stations = {ride["from"] for ride in graph["rides"]}
stations.update(ride["to"] for ride in graph["rides"])

print(f"Stations: {len(stations)}", flush=True)
print(f"Rides: {len(graph['rides'])}", flush=True)
print(f"Transfers: {len(graph['transfers'])}", flush=True)