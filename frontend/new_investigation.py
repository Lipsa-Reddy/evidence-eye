
import uuid
from datetime import datetime

import streamlit as st

from database.database import (
    get_investigations,
    save_investigation,
    log_activity,
)


def render_new_investigation():
    """Render the investigation creation interface."""

    if "investigations" not in st.session_state:
        st.session_state.investigations = get_investigations()

    st.markdown(
        """
        <style>
        .case-intro {
            color: #94a3b8;
            margin-top: -10px;
            margin-bottom: 24px;
        }
        .case-panel {
            background: #151f32;
            border: 1px solid #29364b;
            border-radius: 12px;
            padding: 20px;
            margin-bottom: 16px;
        }
        .case-label {
            color: #94a3b8;
            font-size: 13px;
        }
        .case-value {
            color: #f8fafc;
            font-size: 24px;
            font-weight: 700;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.title("Create New Investigation")

    st.markdown(
        '<p class="case-intro">'
        "Register a case before uploading and analyzing digital evidence."
        "</p>",
        unsafe_allow_html=True,
    )

    cases = st.session_state.investigations

    total_cases = len(cases)
    active_cases = sum(
        1 for case in cases if case.get("status") == "Active"
    )

    col1, col2 = st.columns(2)

    with col1:
        st.markdown(
            f"""
            <div class="case-panel">
                <div class="case-label">Total Registered Investigations</div>
                <div class="case-value">{total_cases}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col2:
        st.markdown(
            f"""
            <div class="case-panel">
                <div class="case-label">Active Cases</div>
                <div class="case-value">{active_cases}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.subheader("Investigation Details")

    with st.form("new_investigation_form", clear_on_submit=True):

        case_title = st.text_input(
            "Investigation Title *",
            placeholder="Example: Digital Image Evidence Review",
            max_chars=120,
        )

        col1, col2 = st.columns(2)

        with col1:
            investigator = st.text_input(
                "Investigator Name *",
                placeholder="Enter investigator name",
                max_chars=100,
            )

        with col2:
            reference = st.text_input(
                "External Case Reference",
                placeholder="Optional reference number",
                max_chars=80,
            )

        description = st.text_area(
            "Case Description *",
            placeholder=(
                "Describe the purpose and scope of this "
                "digital evidence investigation..."
            ),
            max_chars=2000,
            height=130,
        )

        col1, col2 = st.columns(2)

        with col1:
            priority = st.selectbox(
                "Investigation Priority",
                ["Normal", "High", "Critical"],
            )

        with col2:
            category = st.selectbox(
                "Investigation Category",
                [
                    "Image Evidence",
                    "Document Evidence",
                    "File Duplicate Analysis",
                    "Digital Media",
                    "Other",
                ],
            )

        submitted = st.form_submit_button(
            "Create Investigation",
            width="stretch",
            type="primary",
        )

        if submitted:
            errors = []

            if not case_title.strip():
                errors.append("Investigation title is required.")

            if not investigator.strip():
                errors.append("Investigator name is required.")

            if not description.strip():
                errors.append("Case description is required.")

            if errors:
                for error in errors:
                    st.error(error)

            else:
                case_id = (
                    "EE-"
                    + datetime.now().strftime("%Y%m%d")
                    + "-"
                    + uuid.uuid4().hex[:6].upper()
                )

                new_case = {
                    "case_id": case_id,
                    "title": case_title.strip(),
                    "investigator": investigator.strip(),
                    "reference": reference.strip(),
                    "description": description.strip(),
                    "priority": priority,
                    "category": category,
                    "status": "Active",
                    "created_at": datetime.now().strftime(
                        "%d %b %Y, %I:%M %p"
                    ),
                    "file_count": 0,
                }

                try:
                    # Save the investigation to SQLite first.
                    save_investigation(new_case)

                    # Record the investigation creation event.
                    log_activity(
                        case_id,
                        "INVESTIGATION_CREATED",
                        f"Investigation '{new_case['title']}' was created.",
                        {
                          "case_id": case_id,
                          "title": new_case["title"],
                          "investigator": new_case["investigator"],
                          "category": new_case["category"],
                          "priority": new_case["priority"],
    },
)

                    # Update Streamlit session state only after
                    # the database operation succeeds.
                    existing_ids = {
                        case.get("case_id")
                        for case in st.session_state.investigations
                    }

                    if case_id not in existing_ids:
                        st.session_state.investigations.append(new_case)

                    st.session_state.selected_case_id = case_id

                    st.success(
                        f"Investigation {case_id} created and saved successfully."
                    )

                    st.info(
                        "Your investigation is now stored in the local SQLite database."
                    )

                except Exception as error:
                    st.error(
                        f"Could not save the investigation: {error}"
                    )

    st.divider()

    st.subheader("Recently Created Investigations")

    if not st.session_state.investigations:
        st.info("No investigations have been created yet.")

    else:
        for case in reversed(st.session_state.investigations[-5:]):

            with st.container(border=True):
                col1, col2 = st.columns([3, 1])

                with col1:
                    st.markdown(f"**{case['title']}**")

                    st.caption(
                        f"{case['case_id']} · "
                        f"{case['category']} · "
                        f"{case['created_at']}"
                    )

                with col2:
                    st.caption("Status")
                    st.success(case.get("status", "Active"))

                st.caption(
                    f"Investigator: {case['investigator']} | "
                    f"Priority: {case.get('priority', 'Normal')}"
                )
