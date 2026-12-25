from app.routing import find_route


def ride(start, end, route, minutes):
    return {"from": start, "to": end, "route": route, "minutes": minutes}


def make_graph():
    return {
        "rides": {
            "A": [ride("A", "B", "1", 5), ride("A", "B", "2", 4)],
            "B": [ride("B", "C", "1", 5), ride("B", "D", "3", 5)],
        },
        "transfers": {
            "B": [{"from": "B", "to": "B", "minutes": 3}],
        },
    }


def test_stays_on_one_train_when_changing_is_slower():
    result = find_route(make_graph(), "A", "C")

    assert result["minutes"] == 14
    assert len(result["legs"]) == 1
    assert result["legs"][0]["route"] == "1"
    assert result["legs"][0]["stations"] == ["A", "B", "C"]


def test_changes_trains_when_needed():
    result = find_route(make_graph(), "A", "D")

    # 4 wait + 4 ride + 3 change + 4 wait + 5 ride
    assert result["minutes"] == 20
    assert [leg["route"] for leg in result["legs"]] == ["2", "3"]


def test_same_station_needs_no_train():
    assert find_route(make_graph(), "A", "A") == {"minutes": 0, "legs": []}


def test_returns_none_when_there_is_no_route():
    assert find_route(make_graph(), "C", "A") is None