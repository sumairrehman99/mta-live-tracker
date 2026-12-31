import streamlit as st


pages = [
    st.Page("directions.py", title="Directions", icon=":material/directions:", default=True),
    st.Page("insights.py", title="Insights", icon=":material/bar_chart:"),
]

st.navigation(pages, position="top").run()