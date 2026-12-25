import numpy as np
import pandas as pd

from scripts.build_reliability import sample_waits, summarize


def make_rows(route, seconds):
    return pd.DataFrame({
        "route_id": route,
        "from_station": "127",
        "to_station": "128",
        "seconds": seconds,
    })


def test_saves_fastest_usual_and_slowest_times():
    rows = make_rows("1", range(60, 181, 5))
    times = summarize(rows, "seconds")["1|127|128"]

    assert times[0] == 1.0
    assert times[10] == 2.0
    assert times[-1] == 3.0


def test_connections_with_few_trains_are_skipped():
    assert summarize(make_rows("W", [120, 130]), "seconds") == {}


def test_uneven_trains_mean_longer_waits():
    even = sample_waits(np.array([360.0, 360.0]))
    uneven = sample_waits(np.array([120.0, 600.0]))

    assert abs(even.mean() - 180) < 10
    assert uneven.mean() > even.mean() + 60