import streamlit as st

from frontend.dashboard import main

st.set_page_config(
    page_title="EVIDENCE EYE",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded"
)

main()