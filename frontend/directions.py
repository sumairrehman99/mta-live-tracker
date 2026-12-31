import os
from datetime import datetime, timedelta

import requests
import streamlit as st
from streamlit_geolocation import streamlit_geolocation
from streamlit_searchbox import st_searchbox

from app.station_lookup import get_all_routes, get_stops_for_route
from app.periods import NAMES, NEW_YORK, get_period


API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="MTA Train Arrivals", layout="centered")

st.title("MTA Train Arrivals")


@st.cache_data
def cached_routes():
    return get_all_routes()


@st.cache_data
def cached_stops_for_route(route):
    return get_stops_for_route(route)


@st.cache_data(ttl=60)
def cached_alerts():
    response = requests.get(f"{API_URL}/alerts", timeout=15)
    response.raise_for_status()
    return response.json()["alerts"]


def format_alert_time(value):
    return datetime.fromisoformat(value).strftime("%a %b %-d, %-I:%M %p")


def show_alerts(alerts):
    if not alerts:
        st.info("No alerts.")
        return

    for alert in alerts:
        with st.expander(alert["title"]):
            st.caption("Planned work" if alert["planned"] else "Service disruption")

            if alert["starts"]:
                st.write(f"**Starts:** {format_alert_time(alert['starts'])}")

            if alert["ends"]:
                st.write(f"**Ends:** {format_alert_time(alert['ends'])}")

            if alert["details"]:
                st.write(alert["details"])


with st.expander("Service Alerts"):
    alert_route = st.selectbox(
        "Line",
        cached_routes(),
        index=None,
        placeholder="All lines",
        key="alert_route",
    )

    try:
        alerts = cached_alerts()
    except requests.RequestException:
        alerts = None
        st.warning("Service alerts are unavailable right now.")

    if alerts is not None:
        if alert_route:
            # Express trains such as the 6X share alerts with their main line
            main_route = alert_route.removesuffix("X")
            alerts = [alert for alert in alerts if main_route in alert["routes"]]

        current = [alert for alert in alerts if alert["status"] == "current"]
        upcoming = [alert for alert in alerts if alert["status"] == "upcoming"]

        current_tab, upcoming_tab = st.tabs([
            f"Now ({len(current)})",
            f"Next 7 days ({len(upcoming)})",
        ])

        with current_tab:
            show_alerts(current)

        with upcoming_tab:
            show_alerts(upcoming)


location = streamlit_geolocation()

st.subheader("Plan a Trip")


@st.cache_data(ttl=3600)
def search_places(query):
    response = requests.get(f"{API_URL}/places", params={"query": query}, timeout=15)
    response.raise_for_status()
    return response.json()["places"]


@st.cache_data(ttl=3600)
def cached_trip(start_lat, start_lon, end_lat, end_lon, period):
    response = requests.get(
        f"{API_URL}/trip",
        params={
            "start_lat": start_lat,
            "start_lon": start_lon,
            "end_lat": end_lat,
            "end_lon": end_lon,
            "period": period,
        },
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def suggest_places(query):
    if len(query.strip()) < 3:
        return []

    try:
        places = search_places(query)
    except requests.RequestException:
        return []

    # The first part is shown in the list, the second is returned when picked
    return [(place["name"], place) for place in places]


def choose_place(label, key):
    return st_searchbox(
        suggest_places,
        label=label,
        placeholder="Start typing an address or place",
        debounce=300,
        edit_after_submit="option",
        key=f"{key}_search",
    )

# Redraw just this part every 30 seconds, so the times stay fresh
@st.fragment(run_every=30)
def show_departures(platforms, walking_minutes):
    try:
        response = requests.get(
            f"{API_URL}/departures",
            params={"platforms": ",".join(platforms)},
            timeout=15,
        )
        response.raise_for_status()
    except requests.RequestException:
        st.warning("Live trains are unavailable right now.")
        return

    trains = [
        train for train in response.json()["departures"]
        if train["minutes_away"] >= walking_minutes
    ]

    if not trains:
        st.write("No live trains you can catch right now.")
        return

    times = ", ".join(
        f"**{train['route'].removesuffix('X')}** in {train['minutes_away']} min"
        for train in trains[:4]
    )
    st.write(f"Next trains you can catch: {times}")


def show_trip(trip, arrival, period):
    if not trip["legs"]:
        st.metric("Walking time", f"{trip['minutes']} min")
        st.write("Walk the whole way. The subway is not faster, or is too far away.")
        return

    usual, safe = st.columns(2)
    usual.metric("Usually", f"{trip['usual_minutes']} min")
    safe.metric("To be on time 9 times out of 10", f"{trip['safe_minutes']} min")

    if arrival:
        leave = arrival - timedelta(minutes=trip["safe_minutes"])
        st.success(f"Leave by **{leave:%a %-I:%M %p}** to arrive by {arrival:%-I:%M %p}")

    legs = trip["legs"]
    st.write(f"Walk {trip['walk_to_station']} min to **{legs[0]['from']}**")

    # Live trains only help someone who is leaving now
    if not arrival:
        show_departures(trip["platforms"], trip["walk_to_station"])

    for leg in legs:
        stops = "1 stop" if leg["stops"] == 1 else f"{leg['stops']} stops"
        lines = " or ".join(leg["lines"])
        st.write(f"Take the **{lines}** from {leg['from']} to **{leg['to']}** ({stops})")

    st.write(f"Walk {trip['walk_from_station']} min to your destination")

    risky = legs[trip["riskiest_leg"]]
    st.info(f"Least predictable part: waiting for the {' or '.join(risky['lines'])} at {risky['from']}")

    days = trip["days_of_data"]
    source = f"Days of real trains: {days}" if days else "Timetable only, no real trains yet"
    st.caption(f"{NAMES[period].capitalize()} service. {source}.")


use_my_location = st.checkbox("Start from my location")
start = None

if use_my_location:
    if location and location["latitude"] is not None:
        start = {"lat": location["latitude"], "lon": location["longitude"]}
    else:
        st.info("Click the location button above first.")
else:
    start = choose_place("From", "start")

end = choose_place("To", "end")
arrive_by = st.time_input("Arrive by (optional)", value=None, step=300)
st.caption("Place search: NYC GeoSearch and © OpenStreetMap contributors")

now = datetime.now(NEW_YORK)
arrival = None

if arrive_by:
    arrival = datetime.combine(now.date(), arrive_by, tzinfo=NEW_YORK)

    # A time that has already passed means tomorrow
    if arrival < now:
        arrival += timedelta(days=1)

period = get_period(arrival or now)

if start and end:
    try:
        trip = cached_trip(start["lat"], start["lon"], end["lat"], end["lon"], period)
        show_trip(trip, arrival, period)
    except requests.RequestException:
        st.warning("Could not plan this trip right now.")


st.divider()

st.subheader("Search by Route")

route = st.selectbox(
    "Route",
    cached_routes(),
    index=None,
    placeholder="Select route",
)

direction = st.selectbox(
    "Direction",
    ["N", "S"],
    index=None,
    placeholder="Select direction",
)

if route and direction:
    route_stops = cached_stops_for_route(route)

    route_stops = route_stops[
        route_stops["stop_id"].astype(str).str.endswith(direction)
    ]

    if route_stops.empty:
        st.error("No stops found for that route/direction.")
        st.stop()

    stop_name = st.selectbox(
        "Stop",
        route_stops["stop_name"].unique(),
        index=None,
        placeholder="Select stop",
        key=f"stop_{route}_{direction}",
    )

    if stop_name:
        matching_stop = route_stops[
            route_stops["stop_name"] == stop_name
        ].iloc[0]

        required_stop_id = matching_stop["stop_id"]

        if st.button("Get Arrivals"):
            response = requests.get(
                f"{API_URL}/arrivals",
                params={
                    "route": route,
                    "stop_id": required_stop_id,
                },
                timeout=15,
            )

            if response.status_code != 200:
                st.error(f"API error: {response.status_code}")
                st.code(response.text)
                st.stop()

            data = response.json()

            if "message" in data:
                st.warning(data["message"])
                st.stop()

            arrivals = data.get("arrivals", [])

            if not arrivals:
                st.warning("No upcoming arrivals found.")
                st.stop()

            st.subheader(
                f"{data['route_id']} train: {data.get('stop_name', stop_name)}"
            )

            for arrival in arrivals:
                st.metric(
                    label=data.get("stop_name", stop_name),
                    value=f"{arrival['minutes_away']} min",
                )