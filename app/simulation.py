import json

import numpy as np


TRIPS = 1000
PERCENTILES = np.arange(0, 101, 5)

# Used when the timetable has no average wait for a line
DEFAULT_WAIT = 4


def load_reliability():
    with open("data/reliability.json") as f:
        return json.load(f)


def draw(rng, times):
    # Pick 1,000 random points between the fastest and slowest times seen
    return np.interp(rng.random(TRIPS) * 100, PERCENTILES, times)


def get_waits(reliability, option):
    first, second = option["stations"][:2]
    real_waits = reliability["waits"].get(f"{option['route']}|{first}|{second}")

    if real_waits:
        return real_waits

    # Without real data, spread the wait evenly around the timetable's average
    return PERCENTILES / 100 * 2 * option.get("wait", DEFAULT_WAIT)


def simulate_leg(rng, reliability, options):
    waits = []
    rides = []

    for option in options:
        route = option["route"]
        waits.append(draw(rng, get_waits(reliability, option)))
        ride = np.zeros(TRIPS)

        for start, end, minutes in option["rides"]:
            times = reliability["rides"].get(f"{route}|{start}|{end}")
            # Fall back to the timetable if there is no real data
            ride += draw(rng, times) if times else minutes

        rides.append(ride)

    waits = np.array(waits)
    rides = np.array(rides)

    # Riders take whichever of these lines comes first
    first_train = waits.argmin(axis=0)
    runs = np.arange(TRIPS)

    return waits[first_train, runs], rides[first_train, runs]


def simulate_trip(reliability, legs, fixed_minutes):
    # The same seed gives the same answer each time the page is refreshed
    rng = np.random.default_rng(1)
    totals = np.full(TRIPS, float(fixed_minutes))
    risks = []

    for options in legs:
        wait, ride = simulate_leg(rng, reliability, options)
        totals += wait + ride
        risks.append(np.percentile(wait, 90) - np.percentile(wait, 50))

    return {
        "usual_minutes": round(np.percentile(totals, 50)),
        "safe_minutes": round(np.percentile(totals, 90)),
        "riskiest_leg": int(np.argmax(risks)),
    }