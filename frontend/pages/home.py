import streamlit as st
import pandas as pd

from database.database import get_all_investigations, get_investigation_by_id
from frontend.components.cards import metric_card, section_header


def render_home():

    # Header
    st.markdown("""
    <div style="padding: 10px 0 20px 0;">
        <h1 style="color:#60a5fa; font-size:38px; margin-bottom:0;">
            Welcome to EVIDENCE EYE
        </h1>
        <p style="color:#94a3b8; font-size:15px;">
            Your digital forensic evidence analysis workspace.
        </p>
    </div>
    """, unsafe_allow_html=True)

    # Fetch investigations
    investigations = get_all_investigations()

    total_cases = len(investigations)
    total_files = sum(item["total_files"] for item in investigations)

    duplicate_groups = 0
    near_duplicate_pairs = 0

    for item in investigations:

        investigation = get_investigation_by_id(item["id"])

        if investigation:

            results = investigation["results"]

            duplicate_groups += len(results.get("exact_duplicates", {}))

            near_duplicate_pairs += len(
                results.get("image_analysis", {}).get(
                    "near_duplicate_pairs", []
                )
            )

    # Statistics
    st.markdown("### 📊 Workspace Overview")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        metric_card(
            "Investigations",
            total_cases,
            "Total saved cases",
            "#60a5fa",
            "📁"
        )

    with col2:
        metric_card(
            "Files Analysed",
            total_files,
            "Across all investigations",
            "#a78bfa",
            "📄"
        )

    with col3:
        metric_card(
            "Duplicate Groups",
            duplicate_groups,
            "Exact SHA-256 matches",
            "#f87171",
            "🔴"
        )

    with col4:
        metric_card(
            "Similar Image Pairs",
            near_duplicate_pairs,
            "Require visual review",
            "#fbbf24",
            "🟠"
        )

    st.write("")
    st.divider()

    # Quick action
    section_header(
        "🚀 Quick Actions",
        "Start an investigation or review your previous work."
    )

    col1, col2 = st.columns(2)

    with col1:

        if st.button(
            "➕  Create New Investigation",
            type="primary",
            use_container_width=True
        ):

            st.session_state.page = "New Investigation"
            st.rerun()

    with col2:

        if st.button(
            "📂  View All Investigations",
            use_container_width=True
        ):

            st.session_state.page = "All Investigations"
            st.rerun()

    st.write("")
    st.divider()

    # Recent activity
    section_header(
        "🕒 Recent Investigations",
        "Your latest saved investigation records."
    )

    if investigations:

        recent = investigations[:5]

        dataframe = pd.DataFrame(recent)

        st.dataframe(
            dataframe,
            use_container_width=True,
            hide_index=True
        )

        selected_id = st.selectbox(
            "Select a case to view",
            [item["id"] for item in investigations],
            format_func=lambda case_id: next(
                f"#{item['id']} — {item['case_name']}"
                for item in investigations
                if item["id"] == case_id
            )
        )

        if st.button("View Selected Investigation"):

            investigation = get_investigation_by_id(selected_id)

            if investigation:

                st.session_state.latest_investigation = {
                    "investigation_id": investigation["id"],
                    "case_name": investigation["case_name"],
                    "results": investigation["results"]
                }

                st.session_state.page = "All Investigations"
                st.rerun()

    else:

        st.info(
            "No investigations available yet. "
            "Create your first investigation to get started."
        )

    st.write("")
    st.divider()

    # Capabilities
    section_header("🛡️ What EVIDENCE EYE Can Do")

    col1, col2 = st.columns(2)

    with col1:

        st.markdown("""
        **🔐 Exact Duplicate Detection**

        Identify files with identical SHA-256 hashes.

        **🖼️ Image Similarity Analysis**

        Find visually similar images using perceptual hashing.
        """)

    with col2:

        st.markdown("""
        **📋 Metadata Extraction**

        Examine file properties and timestamps.

        **🛡️ Integrity Verification**

        Check files against previously recorded hash values.
        """)

    st.caption(
        "EVIDENCE EYE | Every File Has a Story. "
        "Every Duplicate Has a Connection."
    )