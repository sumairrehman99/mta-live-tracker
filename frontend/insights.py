import json

import altair as alt
import pandas as pd
import streamlit as st


BLUE = "#2a78d6"
LIGHT_TO_DARK = ["#cde2fb", "#6da7ec", "#2a78d6", "#0d366b"]

# Clearer names for the shuttles and express trains
LINE_NAMES = {
    "6X": "6 express",
    "7X": "7 express",
    "FS": "S (Franklin)",
    "GS": "S (42 St)",
    "H": "S (Rockaway)",
}

st.set_page_config(page_title="Subway Insights", layout="wide")


@st.cache_data(ttl=600)
def load_insights():
    with open("data/insights.json") as f:
        return json.load(f)


def make_table(rows):
    table = pd.DataFrame(rows)
    table["line"] = table["route_id"].replace(LINE_NAMES)
    return table


def show_lines(lines):
    st.subheader("Which lines have the most long gaps?")
    st.caption("Share of the day with a gap at least twice as long as usual, and 10 minutes or more.")

    chart = alt.Chart(lines).mark_bar(color=BLUE, cornerRadiusEnd=4, size=14).encode(
        x=alt.X("long_gap_percent:Q", title="% of the day"),
        y=alt.Y("line:N", title=None, sort="-x"),
        tooltip=[
            alt.Tooltip("line:N", title="Line"),
            alt.Tooltip("long_gap_percent:Q", title="% of the day"),
            alt.Tooltip("wait:Q", title="Average wait (min)"),
        ],
    )
    st.altair_chart(chart.properties(height=alt.Step(22)), width="stretch")


def show_map(stations):
    st.subheader("Where do riders wait longer than they should?")
    st.caption("Each dot is a station. Bigger and darker means a longer wait than the timetable plans.")

    # Draw the worst stations last, so they are not hidden
    stations = stations.sort_values("extra_wait")
    scale = {"domain": [0, 10], "clamp": True}

    chart = alt.Chart(stations).mark_circle(stroke="white", strokeWidth=1, opacity=1).encode(
        longitude="lon:Q",
        latitude="lat:Q",
        size=alt.Size("extra_wait:Q", scale=alt.Scale(range=[30, 500], **scale), legend=None),
        color=alt.Color(
            "extra_wait:Q",
            title="Extra wait (min)",
            scale=alt.Scale(range=["#9ec5f4", "#2a78d6", "#0d366b"], **scale),
            legend=alt.Legend(type="gradient", orient="top-left"),
        ),
        tooltip=[
            alt.Tooltip("name:N", title="Station"),
            alt.Tooltip("extra_wait:Q", title="Extra wait (min)"),
            alt.Tooltip("wait:Q", title="Average wait (min)"),
        ],
    )
    st.altair_chart(chart.project("mercator").properties(height=650), width="stretch")

    with st.expander("Show the 20 worst stations as a table"):
        worst = stations.sort_values("extra_wait", ascending=False).head(20)
        st.dataframe(
            worst[["name", "extra_wait", "wait"]],
            column_config={
                "name": "Station",
                "extra_wait": "Extra wait (min)",
                "wait": "Average wait (min)",
            },
            hide_index=True,
        )


def show_hours(hours):
    st.subheader("When is each line at its worst?")
    st.caption("Average wait in minutes, by hour of the day in New York.")

    chart = alt.Chart(hours).mark_rect(stroke="white", strokeWidth=1).encode(
        x=alt.X("ny_hour:O", title="Hour of the day", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("line:N", title=None),
        color=alt.Color(
            "wait:Q",
            title="Wait (min)",
            # Anything over 15 minutes gets the darkest color
            scale=alt.Scale(range=LIGHT_TO_DARK, domain=[0, 5, 10, 15], clamp=True),
        ),
        tooltip=[
            alt.Tooltip("line:N", title="Line"),
            alt.Tooltip("ny_hour:O", title="Hour"),
            alt.Tooltip("wait:Q", title="Average wait (min)"),
        ],
    )
    st.altair_chart(chart.properties(height=alt.Step(22)), width="stretch")


st.title("Subway Insights")

insights = load_insights()
days = insights["days"]
st.write(f"Days of live train data: {len(days)}, from {days[0]} to {days[-1]}.")

show_lines(make_table(insights["lines"]))
show_map(pd.DataFrame(insights["stations"]))
show_hours(make_table(insights["hours"]))