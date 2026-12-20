
import streamlit as st

from database.database import initialize_database, get_investigations

from frontend.dashboard import render_dashboard
from frontend.new_investigation import render_new_investigation
from frontend.upload_evidence import render_upload_evidence
from frontend.duplicate_analysis import render_duplicate_analysis
from frontend.image_comparison import render_image_comparison
from frontend.analytics import render_analytics
from frontend.reports import render_reports
from frontend.integrity_verification import render_integrity_verification

# ---------------------------------
# PAGE CONFIGURATION
# ---------------------------------

st.set_page_config(
    page_title="EVIDENCE EYE | Digital Forensics",
    page_icon="🔎",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ---------------------------------
# DATABASE INITIALIZATION
# ---------------------------------

initialize_database()

# Load investigations from SQLite once per Streamlit session.
if "investigations" not in st.session_state:
    st.session_state.investigations = get_investigations()

if "selected_case_id" not in st.session_state:
    st.session_state.selected_case_id = None


# ---------------------------------
# GLOBAL APPLICATION THEME
# ---------------------------------

st.markdown(
    """
    <style>
    .stApp {
        background-color: #0b1220;
        color: #e2e8f0;
    }

    [data-testid="stSidebar"] {
        background-color: #111a2b;
        border-right: 1px solid #263449;
    }

    [data-testid="stSidebar"] h1 {
        color: #a5b4fc;
    }

    [data-testid="stSidebar"] p {
        color: #94a3b8;
    }

    .stButton button {
        border-radius: 8px;
        border: 1px solid #394b68;
        background-color: #1b2940;
        color: #e2e8f0;
        font-weight: 600;
    }

    .stButton button:hover {
        border-color: #818cf8;
        color: white;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------
# SIDEBAR
# ---------------------------------

with st.sidebar:
    st.title("🔎 EVIDENCE EYE")
    st.caption("DIGITAL FORENSICS PLATFORM")
    st.divider()

    pages = [
    "Dashboard",
    "New Investigation",
    "Upload Evidence",
    "Duplicate Analysis",
    "Image Comparison",
    "Integrity Verification",
    "Analytics",
    "Reports",
  ]
    if "current_page" not in st.session_state:
        st.session_state.current_page = "Dashboard"

    selected_page = st.radio(
        "MAIN MENU",
        pages,
        key="current_page",
    )

    st.divider()
    st.caption("FORENSIC TECHNOLOGY")
    st.caption("FOR05 | 24-Hour Hackathon")


# ---------------------------------
# PAGE ROUTING
# ---------------------------------

if selected_page == "Dashboard":
    render_dashboard()

elif selected_page == "New Investigation":
    render_new_investigation()

elif selected_page == "Upload Evidence":
    render_upload_evidence()

elif selected_page == "Duplicate Analysis":
    render_duplicate_analysis()

elif selected_page == "Image Comparison":
    render_image_comparison()

elif selected_page == "Integrity Verification":
    render_integrity_verification()

elif selected_page == "Analytics":
    render_analytics()

elif selected_page == "Reports":
    render_reports()
