
from collections import Counter

import streamlit as st
import pandas as pd
import plotly.express as px

from database.database import (
    get_investigations,
    get_evidence_records,
    get_latest_analysis,
)


def navigate_to_page(page):
    """Navigate using the sidebar radio widget callback."""
    st.session_state["current_page"] = page


def render_dashboard():

    # -------------------------------
    # DASHBOARD STYLING
    # -------------------------------

    st.markdown("""
    <style>
    .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
    }

    .dashboard-subtitle {
        color: #94a3b8;
        font-size: 14px;
        margin-top: -12px;
    }

    .section-heading {
        color: #e2e8f0;
        font-size: 19px;
        font-weight: 650;
        margin-bottom: 12px;
    }

    .metric-label {
        color: #94a3b8;
        font-size: 13px;
        font-weight: 500;
    }

    .metric-value {
        color: #f8fafc;
        font-size: 29px;
        font-weight: 700;
        margin-top: 5px;
    }

    .metric-card {
        background: #151f32;
        border: 1px solid #29364b;
        border-radius: 12px;
        padding: 19px;
        min-height: 115px;
    }

    .metric-icon {
        font-size: 20px;
        margin-bottom: 10px;
    }

    .status-active {
        color: #34d399;
        font-weight: 600;
    }

    .status-completed {
        color: #60a5fa;
        font-weight: 600;
    }

    .status-pending {
        color: #fbbf24;
        font-weight: 600;
    }

    </style>
    """, unsafe_allow_html=True)

    # -------------------------------
    # HEADER
    # -------------------------------

    st.title("Investigation Dashboard")

    st.markdown(
        '<p class="dashboard-subtitle">'
        'Monitor digital evidence, investigations and duplicate analysis.'
        '</p>',
        unsafe_allow_html=True
    )

    st.divider()

    # -------------------------------
    # LIVE DATABASE METRICS
    # -------------------------------

    try:
        cases = get_investigations()
    except Exception as error:
        st.error(f"Could not load dashboard metrics: {error}")
        return

    st.session_state["investigations"] = cases

    total_investigations = len(cases)
    total_files = 0
    total_duplicate_files = 0
    total_similar_pairs = 0
    status_counts = Counter()
    recent_rows = []

    for case in cases:
        case_id = case.get("case_id")
        status_counts[case.get("status") or "Active"] += 1

        try:
            evidence = get_evidence_records(case_id)
            duplicate = get_latest_analysis(case_id, "duplicate") or {}
            image = get_latest_analysis(case_id, "image") or {}
        except Exception:
            evidence = []
            duplicate = {}
            image = {}

        file_count = len(evidence)
        total_files += file_count
        total_duplicate_files += int(duplicate.get("duplicate_file_count", 0))
        total_similar_pairs += len(image.get("comparisons", []))

        recent_rows.append({
            "Case ID": case_id,
            "Investigation": case.get("title", "Untitled"),
            "Files": file_count,
            "Status": case.get("status") or "Active",
        })

    non_duplicate_files = max(total_files - total_duplicate_files, 0)

    st.caption("LIVE DATABASE METRICS")

    metrics = [
        ("📁", "Total Investigations", f"{total_investigations:,}"),
        ("📄", "Evidence Files", f"{total_files:,}"),
        ("🔁", "Duplicate Files", f"{total_duplicate_files:,}"),
        ("🖼️", "Image Pairs Compared", f"{total_similar_pairs:,}"),
    ]

    columns = st.columns(4)

    for column, (icon, label, value) in zip(columns, metrics):
        with column:
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-icon">{icon}</div>
                <div class="metric-label">{label}</div>
                <div class="metric-value">{value}</div>
            </div>
            """, unsafe_allow_html=True)

    st.write("")

    # -------------------------------
    # CHART DATA
    # -------------------------------

    left, right = st.columns([1.5, 1])

    with left:

        st.markdown(
            '<div class="section-heading">Evidence Analysis Overview</div>',
            unsafe_allow_html=True
        )

        chart_data = pd.DataFrame({
            "Category": [
                "Other / Unique Files",
                "Exact Duplicates",
                "Image Pairs Compared",
            ],
            "Count": [
                non_duplicate_files,
                total_duplicate_files,
                total_similar_pairs,
            ],
        })

        fig = px.bar(
            chart_data,
            x="Category",
            y="Count",
            color="Category",
            text="Count",
            color_discrete_sequence=[
                "#818cf8",
                "#38bdf8",
                "#a78bfa",
            ]
        )

        fig.update_layout(
            height=330,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font_color="#cbd5e1",
            showlegend=False,
            margin=dict(l=15, r=15, t=20, b=15),
            xaxis_title=None,
            yaxis_title="Count",
        )

        fig.update_xaxes(showgrid=False)
        fig.update_yaxes(gridcolor="#29364b")

        st.plotly_chart(fig, width="stretch")

    with right:

        st.markdown(
            '<div class="section-heading">Investigation Status</div>',
            unsafe_allow_html=True
        )

        if status_counts:
            status_data = pd.DataFrame({
                "Status": list(status_counts.keys()),
                "Count": list(status_counts.values()),
            })

            pie = px.pie(
                status_data,
                names="Status",
                values="Count",
                hole=0.65,
                color="Status",
                color_discrete_map={
                    "Completed": "#38bdf8",
                    "Active": "#34d399",
                    "Pending": "#fbbf24",
                }
            )

            pie.update_layout(
                height=330,
                paper_bgcolor="rgba(0,0,0,0)",
                font_color="#cbd5e1",
                margin=dict(l=10, r=10, t=20, b=10),
                legend=dict(orientation="h", y=-0.1),
            )

            st.plotly_chart(pie, width="stretch")
        else:
            st.info("Create an investigation to view status distribution.")

    # -------------------------------
    # RECENT INVESTIGATIONS
    # -------------------------------

    st.divider()

    st.markdown(
        '<div class="section-heading">Recent Investigations</div>',
        unsafe_allow_html=True
    )

    if recent_rows:
        investigations_df = pd.DataFrame(recent_rows[:10])
        st.dataframe(
            investigations_df,
            width="stretch",
            hide_index=True,
            column_config={
                "Case ID": st.column_config.TextColumn("Case ID"),
                "Investigation": st.column_config.TextColumn("Investigation"),
                "Files": st.column_config.NumberColumn("Files", format="%d"),
                "Status": st.column_config.TextColumn("Status"),
            },
        )
    else:
        st.info("No investigations have been registered yet.")


    # -------------------------------
    # QUICK ACTIONS
    # -------------------------------

    st.divider()

    st.markdown(
        '<div class="section-heading">Quick Actions</div>',
        unsafe_allow_html=True
    )

    col1, col2, col3 = st.columns(3)

    with col1:
        st.button(
            "+ New Investigation",
            width="stretch",
            on_click=navigate_to_page,
            args=("New Investigation",)
        )

    with col2:
        st.button(
            "↑ Upload Evidence",
            width="stretch",
            on_click=navigate_to_page,
            args=("Upload Evidence",)
        )

    with col3:
        st.button(
            "View Reports",
            width="stretch",
            on_click=navigate_to_page,
            args=("Reports",)
        )
