import pandas as pd

from scripts.build_insights import prepare_gaps, summarize


TIMETABLE = pd.DataFrame([{
    "period": "weekday",
    "route_id": "C",
    "from_station": "A24",
    "to_station": "A25",
    "timetable_wait": 5.0,
}])


def make_gaps(minutes, station="A24"):
    return pd.DataFrame({
        "period": "weekday",
        "route_id": "C",
        "from_station": station,
        "to_station": "A25",
        "gap_seconds": [minute * 60 for minute in minutes],
    })


def test_finds_long_gaps():
    gaps = prepare_gaps(make_gaps([10, 10, 10, 30]), TIMETABLE)
    line = summarize(gaps, ["route_id"]).iloc[0]

    # 30 of the 60 minutes were in one long gap
    assert line["long_gap_percent"] == 50
    assert line["wait"] == 10
    assert line["extra_wait"] == 5


def test_even_trains_have_no_long_gaps():
    gaps = prepare_gaps(make_gaps([10, 10, 10]), TIMETABLE)
    line = summarize(gaps, ["route_id"]).iloc[0]

    assert line["long_gap_percent"] == 0
    assert line["extra_wait"] == 0


def test_connections_missing_from_the_timetable_are_dropped():
    assert prepare_gaps(make_gaps([10, 10], station="R16"), TIMETABLE).empty