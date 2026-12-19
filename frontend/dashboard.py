import json
import re
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st

from backend.analysis import run_and_save_investigation
from backend.integrity import verify_file_integrity
from database.database import (
    initialize_database,
    get_all_investigations,
    get_investigation_by_id
)


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

UPLOAD_DIR = Path("uploaded_evidence")


def apply_style():

    st.markdown("""
    <style>
    .stApp {
        background: #f5f7fb;
        color: #172033;
    }

    [data-testid="stHeader"] {
        background: #f5f7fb;
    }

    .block-container {
        max-width: 1250px;
        padding-top: 2rem;
    }

    h1, h2, h3 {
        color: #172033;
    }

    div[data-testid="stMetric"] {
        background: white;
        border: 1px solid #e2e8f0;
        padding: 18px;
        border-radius: 10px;
    }

    .stButton button {
        border-radius: 7px;
        font-weight: 600;
    }

    .status {
        padding: 5px 10px;
        border-radius: 5px;
        font-weight: 600;
        display: inline-block;
    }

    .red {
        background: #fee2e2;
        color: #b91c1c;
    }

    .green {
        background: #dcfce7;
        color: #166534;
    }

    .amber {
        background: #fef3c7;
        color: #92400e;
    }

    </style>
    """, unsafe_allow_html=True)


# --------------------------------------------------
# ANALYSIS HELPERS
# --------------------------------------------------

def build_file_results(results):

    duplicate_paths = set()

    for files in results["exact_duplicates"].values():
        duplicate_paths.update(files)

    near_paths = set()

    for pair in results["image_analysis"]["near_duplicate_pairs"]:
        near_paths.add(pair["image1"])
        near_paths.add(pair["image2"])

    rows = []

    for metadata in results["metadata"]:

        path = metadata["file_path"]

        if path in duplicate_paths:
            status = "DUPLICATE"

        elif path in near_paths:
            status = "NEAR DUPLICATE"

        else:
            status = "UNIQUE"

        rows.append({
            "File Name": metadata["file_name"],
            "File Type": metadata["file_extension"] or "Unknown",
            "Size (Bytes)": metadata["file_size_bytes"],
            "Status": status,
            "Path": path
        })

    return rows


def status_badge(status):

    if status == "DUPLICATE":
        css = "red"
        label = "DUPLICATE"

    elif status == "NEAR DUPLICATE":
        css = "amber"
        label = "NEAR DUPLICATE"

    else:
        css = "green"
        label = "UNIQUE"

    st.markdown(
        f'<span class="status {css}">{label}</span>',
        unsafe_allow_html=True
    )


# --------------------------------------------------
# NEW INVESTIGATION
# --------------------------------------------------

def upload_and_analyse():

    st.title("New Investigation")

    st.write(
        "Upload your evidence files. EVIDENCE EYE will analyse "
        "duplicates, image similarities and file metadata."
    )

    case_name = st.text_input(
        "Investigation name",
        placeholder="Enter a name for this investigation"
    )

    uploaded_files = st.file_uploader(
        "Upload evidence files",
        accept_multiple_files=True,
        help="Use synthetic or authorised, non-sensitive files."
    )

    if uploaded_files:

        st.write(f"**{len(uploaded_files)} files selected**")

        total_size = sum(f.size for f in uploaded_files)

        st.caption(
            f"Total upload size: {total_size / (1024 * 1024):.2f} MB"
        )

        with st.expander("Review selected files"):

            for file in uploaded_files:
                st.write(
                    f"{file.name} — {file.size:,} bytes"
                )

    threshold = st.slider(
        "Image similarity sensitivity",
        min_value=0,
        max_value=30,
        value=10,
        help=(
            "A lower threshold is stricter. "
            "A higher threshold may identify more similar-image candidates."
        )
    )

    if st.button(
        "Analyse Evidence",
        type="primary",
        use_container_width=True
    ):

        if not case_name.strip():
            st.error("Enter an investigation name.")

        elif not uploaded_files:
            st.error("Upload at least one file.")

        else:

            try:

                case_folder = UPLOAD_DIR / uuid.uuid4().hex
                case_folder.mkdir(parents=True, exist_ok=True)

                saved_paths = []

                for index, uploaded_file in enumerate(uploaded_files):

                    original_name = Path(uploaded_file.name).name

                    safe_name = re.sub(
                        r"[^a-zA-Z0-9._-]",
                        "_",
                        original_name
                    )

                    destination = (
                        case_folder / f"{index}_{safe_name}"
                    )

                    destination.write_bytes(
                        uploaded_file.getvalue()
                    )

                    saved_paths.append(str(destination))

                with st.spinner(
                    "Analysing your evidence..."
                ):

                    investigation = run_and_save_investigation(
                        case_name.strip(),
                        saved_paths,
                        max_distance=threshold
                    )

                st.session_state.current_investigation = investigation

                st.success("Analysis completed successfully!")

                st.rerun()

            except Exception as error:

                st.error(f"Analysis failed: {error}")


# --------------------------------------------------
# RESULTS
# --------------------------------------------------

def show_results(investigation):

    results = investigation["results"]

    rows = build_file_results(results)

    duplicate_count = sum(
        row["Status"] == "DUPLICATE" for row in rows
    )

    near_count = sum(
        row["Status"] == "NEAR DUPLICATE" for row in rows
    )

    unique_count = sum(
        row["Status"] == "UNIQUE" for row in rows
    )

    rejected_count = len(results["rejected_files"])

    st.title("Investigation Results")

    st.caption(
        f"{investigation['case_name']} | "
        f"Investigation #{investigation['investigation_id']}"
    )

    # Summary cards

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Files Analysed", results["valid_files"])
    c2.metric("Exact Duplicates", duplicate_count)
    c3.metric("Similar Images", near_count)
    c4.metric("Unique Files", unique_count)

    if rejected_count:
        st.warning(f"{rejected_count} file(s) were rejected.")

    st.divider()

    # Search and filter

    st.subheader("Evidence Results")

    search = st.text_input(
        "Search files",
        placeholder="Search by file name..."
    )

    selected_status = st.selectbox(
        "Filter by result",
        [
            "All",
            "DUPLICATE",
            "NEAR DUPLICATE",
            "UNIQUE"
        ]
    )

    filtered_rows = rows

    if search:
        filtered_rows = [
            row for row in filtered_rows
            if search.lower() in row["File Name"].lower()
        ]

    if selected_status != "All":
        filtered_rows = [
            row for row in filtered_rows
            if row["Status"] == selected_status
        ]

    display_rows = [
        {
            "File Name": row["File Name"],
            "File Type": row["File Type"],
            "Size (Bytes)": row["Size (Bytes)"],
            "Result": row["Status"]
        }
        for row in filtered_rows
    ]

    if display_rows:

        st.dataframe(
            pd.DataFrame(display_rows),
            use_container_width=True,
            hide_index=True
        )

        selected_path = st.selectbox(
            "Select a file to inspect",
            [row["Path"] for row in filtered_rows],
            format_func=lambda path: Path(path).name
        )

        selected_row = next(
            row for row in rows
            if row["Path"] == selected_path
        )

        status_badge(selected_row["Status"])

        # File details

        with st.expander("File details", expanded=True):

            metadata = next(
                item for item in results["metadata"]
                if item["file_path"] == selected_path
            )

            st.write("**File name:**", metadata["file_name"])
            st.write("**File size:**", metadata["file_size_bytes"], "bytes")
            st.write("**File extension:**", metadata["file_extension"])
            st.write("**SHA-256:**")

            st.code(metadata["sha256"])

            st.write("**Modified time:**", metadata["modified_time"])
            st.write("**Changed time:**", metadata["changed_time"])

            if selected_row["Status"] == "DUPLICATE":

                st.error(
                    "This file has an exact match based on SHA-256."
                )

                for file_hash, files in results["exact_duplicates"].items():

                    if selected_path in files:

                        st.write("Matching files:")

                        for path in files:
                            st.write(f"- {Path(path).name}")

            elif selected_row["Status"] == "NEAR DUPLICATE":

                st.warning(
                    "This file belongs to at least one "
                    "near-duplicate image pair."
                )

                for pair in results["image_analysis"]["near_duplicate_pairs"]:

                    if selected_path in (
                        pair["image1"],
                        pair["image2"]
                    ):

                        other = (
                            pair["image2"]
                            if pair["image1"] == selected_path
                            else pair["image1"]
                        )

                        st.write("Potential match:", Path(other).name)

                        st.write(
                            "Similarity:",
                            f"{pair['hash_similarity']}%"
                        )

                        st.write(
                            "Hamming distance:",
                            pair["hamming_distance"]
                        )

            else:

                st.success(
                    "No exact or near-duplicate match was detected "
                    "for this file in the current investigation."
                )

        # Integrity verification

        st.subheader("File Integrity")

        integrity_records = results["integrity_records"]

        record = next(
            item for item in integrity_records
            if item["file_path"] == selected_path
        )

        if st.button("Verify File Integrity"):

            verification = verify_file_integrity(record)

            if verification["status"] == "UNCHANGED":
                st.success("Integrity verified: UNCHANGED")

            elif verification["status"] == "MODIFIED":
                st.error("Integrity warning: MODIFIED")

            else:
                st.error("Integrity warning: FILE MISSING")

    else:

        st.info("No files match the selected filters.")

    # Image comparison

    st.divider()

    st.subheader("Image Comparison")

    pairs = results["image_analysis"]["near_duplicate_pairs"]

    if pairs:

        pair_options = list(range(len(pairs)))

        selected_pair_index = st.selectbox(
            "Select an image pair",
            pair_options,
            format_func=lambda i: (
                f"{Path(pairs[i]['image1']).name} "
                f"↔ {Path(pairs[i]['image2']).name}"
            )
        )

        pair = pairs[selected_pair_index]

        col1, col2 = st.columns(2)

        with col1:
            st.write(Path(pair["image1"]).name)
            st.image(pair["image1"], use_container_width=True)

        with col2:
            st.write(Path(pair["image2"]).name)
            st.image(pair["image2"], use_container_width=True)

        st.metric(
            "Perceptual hash similarity",
            f"{pair['hash_similarity']}%"
        )

        st.caption(
            "Similarity is a candidate signal, not proof of "
            "identical origin or authenticity."
        )

    else:

        st.info("No near-duplicate image pairs were detected.")

    # Rejected files

    if results["rejected_files"]:

        with st.expander("View rejected files"):

            st.dataframe(
                pd.DataFrame(results["rejected_files"]),
                use_container_width=True
            )

    # Report downloads

    st.divider()

    st.subheader("Export Investigation")

    report = {
        "investigation_id": investigation["investigation_id"],
        "case_name": investigation["case_name"],
        "results": results
    }

    col1, col2 = st.columns(2)

    with col1:

        st.download_button(
            "Download JSON Report",
            data=json.dumps(report, indent=4),
            file_name="evidence_eye_report.json",
            mime="application/json",
            use_container_width=True
        )

    with col2:

        st.download_button(
            "Download CSV Results",
            data=pd.DataFrame(rows).drop(
                columns=["Path"]
            ).to_csv(index=False),
            file_name="evidence_eye_results.csv",
            mime="text/csv",
            use_container_width=True
        )


# --------------------------------------------------
# MAIN APPLICATION
# --------------------------------------------------

def main():

    initialize_database()
    apply_style()

    # Header

    st.markdown(
        "# EVIDENCE EYE"
    )

    st.caption(
        "Digital Forensic Evidence Analysis Workspace"
    )

    st.divider()

    # Simple navigation

    if "view" not in st.session_state:
        st.session_state.view = "Workspace"

    current = st.session_state.get("current_investigation")

    if current:

        nav_options = [
            "Workspace",
            "Investigation Results",
            "Investigation History"
        ]

    else:

        nav_options = [
            "Workspace",
            "Investigation History"
        ]

    selected_view = st.radio(
        "Navigation",
        nav_options,
        horizontal=True,
        key="main_navigation"
    )

    st.session_state.view = selected_view

    st.divider()

    if selected_view == "Workspace":

        upload_and_analyse()

        if current:

            st.divider()

            if st.button(
                "View Previous Analysis Results",
                use_container_width=True
            ):

                st.session_state.view = "Investigation Results"
                st.rerun()

    elif selected_view == "Investigation Results":

        if current:
            show_results(current)
        else:
            st.info("Run an investigation first.")

    elif selected_view == "Investigation History":

        st.subheader("Previous Investigations")

        investigations = get_all_investigations()

        if investigations:

            st.dataframe(
                pd.DataFrame(investigations),
                use_container_width=True,
                hide_index=True
            )

            selected_id = st.selectbox(
                "Select an investigation",
                [item["id"] for item in investigations],
                format_func=lambda i: next(
                    f"#{item['id']} — {item['case_name']}"
                    for item in investigations
                    if item["id"] == i
                )
            )

            if st.button("Open Investigation"):

                saved = get_investigation_by_id(selected_id)

                if saved:

                    st.session_state.current_investigation = {
                        "investigation_id": saved["id"],
                        "case_name": saved["case_name"],
                        "results": saved["results"]
                    }

                    st.session_state.view = "Investigation Results"

                    st.rerun()

        else:

            st.info("No previous investigations found.")

    st.divider()

    st.caption(
        "EVIDENCE EYE | SHA-256 • Perceptual Hashing • SQLite"
    )