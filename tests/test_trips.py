from app.trips import plan_trip


UNION_SQUARE = (40.7359, -73.9906)
GRAND_CENTRAL = (40.7527, -73.9772)


def test_plans_a_subway_trip():
    trip = plan_trip(UNION_SQUARE, GRAND_CENTRAL)
    leg_minutes = trip["walk_to_station"] + trip["walk_from_station"]

    assert len(trip["legs"]) == 1
    assert "4" in trip["legs"][0]["lines"]
    assert "5" in trip["legs"][0]["lines"]
    assert trip["minutes"] > leg_minutes


def test_short_trips_are_walked():
    trip = plan_trip(GRAND_CENTRAL, (40.7540, -73.9780))

    assert trip["legs"] == []

def test_places_far_from_a_station_still_get_a_train():
    laguardia = (40.7769, -73.8740)
    trip = plan_trip(UNION_SQUARE, laguardia)

    assert trip["legs"]