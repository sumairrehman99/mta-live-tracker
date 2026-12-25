from app.simulation import PERCENTILES, simulate_trip


def make_leg(route="1"):
    return [{"route": route, "stations": ["A", "B"], "rides": [("A", "B", 10)]}]


def make_waits(longest):
    return [longest * percentile / 100 for percentile in PERCENTILES]


def make_reliability(**longest_waits):
    return {
        "rides": {},
        "waits": {f"{route}|A|B": make_waits(longest) for route, longest in longest_waits.items()},
    }


def test_adds_walking_waiting_and_riding():
    reliability = {"rides": {"1|A|B": [12] * 21}, "waits": {"1|A|B": [3] * 21}}
    result = simulate_trip(reliability, [make_leg()], 5)

    assert result["usual_minutes"] == 20
    assert result["safe_minutes"] == 20


def test_uneven_line_needs_more_spare_time():
    reliability = make_reliability(L=4, C=30)
    steady = simulate_trip(reliability, [make_leg("L")], 0)
    uneven = simulate_trip(reliability, [make_leg("C")], 0)

    steady_spare = steady["safe_minutes"] - steady["usual_minutes"]
    uneven_spare = uneven["safe_minutes"] - uneven["usual_minutes"]

    assert uneven_spare > steady_spare


def test_finds_the_riskiest_leg():
    reliability = make_reliability(L=4, C=30)
    result = simulate_trip(reliability, [make_leg("L"), make_leg("C")], 0)

    assert result["riskiest_leg"] == 1


def test_two_lines_mean_a_shorter_wait():
    reliability = make_reliability(**{"4": 10, "5": 10})
    one_line = simulate_trip(reliability, [make_leg("4")], 0)
    two_lines = simulate_trip(reliability, [make_leg("4") + make_leg("5")], 0)

    assert two_lines["usual_minutes"] < one_line["usual_minutes"]