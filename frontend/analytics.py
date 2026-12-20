
from collections import Counter

import pandas as pd
import plotly.express as px
import streamlit as st

from database.database import (
    get_investigations,
    get_evidence_records,
    get_analysis_history,
    get_latest_analysis,
)


def render_analytics():
    st.title("Analytics Dashboard")
    st.caption("Investigation-specific forensic analysis statistics loaded from SQLite.")

    try:
        investigations = get_investigations()
    except Exception as error:
        st.error(f"Could not load investigations: {error}")
        return

    st.session_state["investigations"] = investigations

    if not investigations:
        st.info("Create an investigation before viewing analytics.")
        return

    # Select investigation
    selected_case = st.selectbox(
        "Select Investigation",
        options=investigations,
        format_func=lambda item: f"{item.get('case_id', '')} — {item.get('title', 'Untitled')}",
        key="analytics_case_selector",
    )

    case_id = selected_case.get("case_id")

    try:
        case_uploads = get_evidence_records(case_id)
        analysis_history = get_analysis_history(case_id)
        duplicate_results = get_latest_analysis(case_id, "duplicate") or {}
        image_results = get_latest_analysis(case_id, "image") or {}
    except Exception as error:
        st.error(f"Could not load analytics data: {error}")
        return

    duplicate_groups = duplicate_results.get("duplicate_groups", {})
    image_pairs = image_results.get("comparisons", [])

    total_files = len(case_uploads)
    total_size = sum(
        item.get("size_bytes", item.get("size", 0))
        for item in case_uploads
    )

    duplicate_group_count = len(duplicate_groups)
    duplicate_file_count = sum(
        len(files) for files in duplicate_groups.values()
    )

    integrity_statuses = [
        item.get("integrity_status") or "Not Checked"
        for item in case_uploads
    ]
    verified_count = integrity_statuses.count("Verified")
    failed_count = integrity_statuses.count("Failed")
    unchecked_count = integrity_statuses.count("Not Checked")

    # Metric cards
    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Total Investigations", len(investigations))
    col2.metric("Evidence Files", total_files)
    col3.metric("Exact Duplicate Groups", duplicate_group_count)
    col4.metric("Image Pairs Compared", len(image_pairs))

    icol1, icol2, icol3, icol4 = st.columns(4)
    icol1.metric("Storage Used", f"{total_size / (1024 * 1024):.2f} MB")
    icol2.metric("Verified Evidence", verified_count)
    icol3.metric("Failed Integrity Checks", failed_count)
    icol4.metric("Not Checked", unchecked_count)

    st.divider()

    # File type distribution
    left, right = st.columns(2)

    with left:
        st.subheader("Evidence by File Type")

        if case_uploads:
            extensions = [
                item.get("extension", "Unknown").replace(".", "").upper()
                or "Unknown"
                for item in case_uploads
            ]

            type_counts = Counter(extensions)

            type_df = pd.DataFrame({
                "File Type": list(type_counts.keys()),
                "Files": list(type_counts.values()),
            })

            fig = px.pie(
                type_df,
                names="File Type",
                values="Files",
                hole=0.55,
            )

            st.plotly_chart(fig, width="stretch")
        else:
            st.info("No evidence files uploaded to this investigation.")

    # File size chart
    with right:
        st.subheader("Evidence Storage Distribution")

        if case_uploads:
            size_df = pd.DataFrame({
                "Filename": [
                    item.get("filename", "Unknown")
                    for item in case_uploads
                ],
                "Size (MB)": [
                    round(item.get("size_bytes", item.get("size", 0)) / (1024 * 1024), 3)
                    for item in case_uploads
                ],
            })

            fig = px.bar(
                size_df,
                x="Filename",
                y="Size (MB)",
                title="File Size Distribution",
            )

            fig.update_layout(xaxis_tickangle=-35)
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("Upload evidence to generate this chart.")

    st.divider()

    # Image similarity
    st.subheader("Image Similarity Distribution")

    if image_pairs:
        similarity_df = pd.DataFrame(image_pairs)

        if "similarity_percent" in similarity_df.columns:
            fig = px.histogram(
                similarity_df,
                x="similarity_percent",
                nbins=10,
                title="Similarity Score Distribution",
            )

            st.plotly_chart(fig, width="stretch")
        else:
            st.info("Similarity scores are unavailable.")
    else:
        st.info(
            "No image-comparison results for this investigation. "
            "Run Image Comparison first."
        )

    st.divider()

    # Exact duplicate summary
    st.subheader("Exact Duplicate Summary")

    if duplicate_groups:
        st.metric(
            "Files in Exact Duplicate Groups",
            duplicate_file_count,
        )

        duplicate_rows = [
            {
                "Group": group_name,
                "Number of Files": len(filenames),
                "Files": ", ".join(filenames),
            }
            for group_name, filenames in duplicate_groups.items()
        ]

        st.dataframe(
            pd.DataFrame(duplicate_rows),
            width="stretch",
            hide_index=True,
        )
    else:
        st.info(
            "No duplicate analysis results for this investigation. "
            "Run Duplicate Analysis first."
        )

    st.divider()

    # Evidence register
    st.subheader("Investigation Evidence Register")

    if case_uploads:
        evidence_rows = [
            {
                "Filename": item.get("filename", "Unknown"),
                "Type": item.get("extension", "Unknown"),
                "Size (MB)": round(
                    item.get("size_bytes", item.get("size", 0)) / (1024 * 1024), 3
                ),
                "Integrity": item.get("integrity_status", "Not Checked"),
                "Status": item.get("analysis_status", "Pending"),
            }
            for item in case_uploads
        ]

        st.dataframe(
            pd.DataFrame(evidence_rows),
            width="stretch",
            hide_index=True,
        )
    else:
        st.info("This investigation has no uploaded evidence.")

    st.divider()
    st.subheader("Analysis History")

    if analysis_history:
        history_rows = [
            {
                "Analysis ID": run.get("analysis_id"),
                "Analysis Type": run.get("analysis_type"),
                "Created At": run.get("created_at"),
            }
            for run in analysis_history
        ]
        st.dataframe(
            pd.DataFrame(history_rows),
            width="stretch",
            hide_index=True,
        )
    else:
        st.info("No analysis runs have been recorded for this investigation yet.")
