import json

import pandas as pd

from app.station_lookup import get_stop_name
from scripts.build_reliability import load_table


CONNECTION = ["period", "route_id", "from_station", "to_station"]

# A gap is long if it is twice the usual one, and at least this many minutes
MIN_LONG_GAP = 10


def load_timetable():
    with open("data/graph.json") as f:
        periods = json.load(f)["periods"]

    return pd.DataFrame([
        {
            "period": period,
            "route_id": ride["route"],
            "from_station": ride["from"],
            "to_station": ride["to"],
            "timetable_wait": ride["wait"],
        }
        for period, rides in periods.items()
        for ride in rides
    ])


def prepare_gaps(gaps, timetable):
    # Joining to the timetable drops connections that only odd trains make
    gaps = gaps.merge(timetable, on=CONNECTION)
    gaps["minutes"] = gaps["gap_seconds"] / 60
    usual = gaps.groupby(CONNECTION)["minutes"].transform("median")

    gaps["is_long"] = (gaps["minutes"] >= 2 * usual) & (gaps["minutes"] >= MIN_LONG_GAP)
    gaps["long_minutes"] = gaps["minutes"].where(gaps["is_long"], 0)
    gaps["squared"] = gaps["minutes"] ** 2
    gaps["timetable_total"] = gaps["timetable_wait"] * gaps["minutes"]

    return gaps


def summarize(gaps, columns):
    totals = gaps.groupby(columns)[
        ["minutes", "long_minutes", "squared", "timetable_total"]
    ].sum()

    # Riders are more likely to turn up during a long gap than a short one
    wait = totals["squared"] / (2 * totals["minutes"])
    extra = wait - totals["timetable_total"] / totals["minutes"]

    return pd.DataFrame({
        "wait": wait.round(1),
        "extra_wait": extra.round(1),
        "long_gap_percent": (100 * totals["long_minutes"] / totals["minutes"]).round(1),
    }).reset_index()


def add_locations(stations):
    stops = pd.read_csv("data/stops.txt", dtype={"stop_id": str}).set_index("stop_id")
    ids = stations["from_station"]

    return stations.assign(
        name=ids.map(get_stop_name),
        # Turn anything that is not a number into a blank, then drop it
        lat=pd.to_numeric(ids.map(stops["stop_lat"]), errors="coerce"),
        lon=pd.to_numeric(ids.map(stops["stop_lon"]), errors="coerce"),
    ).dropna(subset=["lat", "lon"])


def main():
    gaps = prepare_gaps(load_table("wait_times"), load_timetable())
    # Nights run so few trains that they would hide the daytime pattern
    daytime = gaps[gaps["period"] != "night"]

    insights = {
        "days": sorted(gaps["day"].unique()),
        "lines": summarize(daytime, ["route_id"]).to_dict("records"),
        "hours": summarize(gaps, ["route_id", "ny_hour"]).to_dict("records"),
        "stations": add_locations(summarize(daytime, ["from_station"])).to_dict("records"),
    }

    with open("data/insights.json", "w") as f:
        json.dump(insights, f)

    print(f"Days: {len(insights['days'])}", flush=True)
    print(f"Lines: {len(insights['lines'])}", flush=True)
    print(f"Stations: {len(insights['stations'])}", flush=True)


if __name__ == "__main__":
    main()