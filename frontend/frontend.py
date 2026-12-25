import os
import requests
import streamlit as st
from streamlit_geolocation import streamlit_geolocation
from datetime import datetime

from app.station_lookup import get_stops_for_route, get_all_routes
from streamlit_searchbox import st_searchbox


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
def cached_trip(start_lat, start_lon, end_lat, end_lon):
    response = requests.get(
        f"{API_URL}/trip",
        params={
            "start_lat": start_lat,
            "start_lon": start_lon,
            "end_lat": end_lat,
            "end_lon": end_lon,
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


def show_trip(trip):
    st.metric("Estimated time", f"{trip['minutes']} min")

    if not trip["legs"]:
        st.write("Walk the whole way. The subway is not faster, or is too far away.")
        return

    legs = trip["legs"]
    st.write(f"Walk {trip['walk_to_station']} min to **{legs[0]['from']}**")

    for leg in legs:
        stops = "1 stop" if leg["stops"] == 1 else f"{leg['stops']} stops"
        lines = " or ".join(leg["lines"])
        st.write(f"Take the **{lines}** from {leg['from']} to **{leg['to']}** ({stops})")

    st.write(f"Walk {trip['walk_from_station']} min to your destination")
    st.caption("Based on the weekday daytime timetable, not live trains.")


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

if start and end:
    try:
        trip = cached_trip(start["lat"], start["lon"], end["lat"], end["lon"])
        show_trip(trip)
    except requests.RequestException:
        st.warning("Could not plan this trip right now.")

st.subheader("Nearby Arrivals")

if st.button("Get Nearby Arrivals"):
    if (
        not location
        or location["latitude"] is None
        or location["longitude"] is None
    ):
        st.warning("Click the location button and allow location access.")
        st.stop()

    response = requests.get(
        f"{API_URL}/nearby_arrivals",
        params={
            "lat": location["latitude"],
            "lon": location["longitude"],
        },
    )

    if response.status_code != 200:
        st.error(f"API error: {response.status_code}")
        st.code(response.text)
        st.stop()

    data = response.json()
    arrivals = data.get("arrivals", [])

    if not arrivals:
        st.warning("No nearby arrivals found yet.")
        st.stop()

    for arrival in arrivals[:10]:
        st.write(
            f"{arrival['route_id']} train — "
            f"{arrival['direction']} — "
            f"{arrival['stop_name']} — "
            f"{arrival['minutes_away']} min — "
            f"{arrival['distance']}m away"
        )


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
                f"{data['route_id']} train — {data.get('stop_name', stop_name)}"
            )

            for arrival in arrivals:
                st.metric(
                    label=data.get("stop_name", stop_name),
                    value=f"{arrival['minutes_away']} min",
                )
            
            
                    