
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import streamlit as st

from backend.hashing import (
    calculate_sha256,
    detect_exact_duplicates,
)

from database.database import (
    get_latest_analysis,
    save_analysis_run,
    log_activity,
)

from frontend.upload_evidence import load_persisted_evidence


def analyse_case_files(case_uploads):
    """Calculate SHA-256 and identify exact duplicate files."""

    hash_rows = []
    duplicate_groups = {}

    with TemporaryDirectory(prefix="evidence_eye_") as temp_dir:
        temp_path = Path(temp_dir)
        file_paths = []
        path_to_record = {}

        for index, record in enumerate(case_uploads):
            original_name = Path(record["filename"]).name
            safe_name = f"{index}_{original_name}"
            working_file = temp_path / safe_name

            working_file.write_bytes(record["content"])
            file_paths.append(working_file)
            path_to_record[str(working_file)] = record

        for working_file in file_paths:
            record = path_to_record[str(working_file)]
            file_hash = calculate_sha256(working_file)

            hash_rows.append({
                "filename": record["filename"],
                "size_bytes": record["size"],
                "sha256": file_hash,
                "upload_id": record["upload_id"],
            })

        detected = detect_exact_duplicates(file_paths)

        for group_number, (file_hash, paths) in enumerate(
            detected.items(), start=1
        ):
            duplicate_groups[f"Group {group_number}"] = [
                path_to_record[str(Path(path))]["filename"]
                for path in paths
            ]

    return {
        "hash_rows": hash_rows,
        "duplicate_groups": duplicate_groups,
        "total_files": len(hash_rows),
        "duplicate_file_count": sum(
            len(files) for files in duplicate_groups.values()
        ),
    }


def render_duplicate_analysis():
    """Render the persistent SHA-256 duplicate analysis page."""

    st.title("Duplicate Analysis")

    st.markdown(
        "Identify byte-for-byte identical evidence files using "
        "SHA-256 cryptographic hashing."
    )

    st.info(
        "Exact duplicate detection compares file contents. "
        "Matching SHA-256 hashes indicate identical file content "
        "for this analysis; they do not establish authenticity "
        "or common origin."
    )

    if "investigations" not in st.session_state:
        st.session_state.investigations = []

    # Load evidence from disk after an application restart.
    if "evidence_uploads" not in st.session_state:
        st.session_state.evidence_uploads = load_persisted_evidence()

    cases = st.session_state.investigations
    uploads = st.session_state.evidence_uploads

    if not cases:
        st.warning(
            "No investigation exists yet. Create an investigation "
            "and upload evidence before running duplicate analysis."
        )

        st.button(
            "Go to New Investigation",
            type="primary",
            on_click=lambda: st.session_state.update(
                {"current_page": "New Investigation"}
            ),
        )
        return

    case_options = {
        f"{case['case_id']} — {case['title']}": case["case_id"]
        for case in cases
    }

    selected_label = st.selectbox(
        "Select investigation",
        list(case_options.keys()),
        key="duplicate_analysis_case",
    )

    selected_case_id = case_options[selected_label]

    case_uploads = [
        item for item in uploads
        if item["case_id"] == selected_case_id
    ]

    usable_uploads = [
        item for item in case_uploads
        if isinstance(item.get("content"), bytes)
    ]

    # Retrieve the latest persisted analysis for this case.
    try:
        results = get_latest_analysis(
            selected_case_id,
            "duplicate",
        ) or {}
    except Exception as error:
        st.error(f"Could not load saved analysis: {error}")
        results = {}

    st.divider()

    metric1, metric2, metric3 = st.columns(3)

    with metric1:
        st.metric("Evidence Files", len(case_uploads))

    with metric2:
        st.metric(
            "Exact Duplicate Groups",
            len(results.get("duplicate_groups", {})),
        )

    with metric3:
        st.metric("Analysis Method", "SHA-256")

    if not case_uploads:
        st.warning(
            "No evidence files have been uploaded to this investigation."
        )

        st.button(
            "Go to Upload Evidence",
            on_click=lambda: st.session_state.update(
                {"current_page": "Upload Evidence"}
            ),
        )
        return

    missing_count = len(case_uploads) - len(usable_uploads)

    if missing_count:
        st.warning(
            f"{missing_count} evidence file(s) could not be read from "
            "storage and will be excluded from a new analysis."
        )

    if not usable_uploads:
        st.error("No readable evidence files are available for analysis.")
        return

    st.subheader("Run Exact Duplicate Detection")

    st.write(
        "The analysis calculates a SHA-256 hash for every readable file "
        "and groups files that have identical hashes."
    )

    if st.button(
        "Run SHA-256 Analysis",
        type="primary",
        width="stretch",
        key="run_sha256_analysis",
    ):
        try:
            with st.spinner("Calculating SHA-256 hashes..."):
                new_results = analyse_case_files(usable_uploads)

            new_results["case_id"] = selected_case_id

            # Persist results in SQLite.
            save_analysis_run(
                selected_case_id,
                "duplicate",
                new_results,
            )

            log_activity(
                selected_case_id,
                "DUPLICATE_ANALYSIS",
                "Exact duplicate analysis completed.",
                {
                    "case_id": selected_case_id,
                    "analysis_type": "sha256_exact_duplicate",
                    "total_files": new_results["total_files"],
                    "duplicate_file_count": new_results["duplicate_file_count"],
                    "duplicate_groups": len(new_results["duplicate_groups"]),
                },
            )
            results = new_results

            st.success(
                "SHA-256 analysis completed and saved successfully."
            )

        except Exception as error:
            st.error(f"Analysis failed: {error}")
            return

    if not results:
        st.caption(
            "Run the analysis to view hash values and duplicate groups."
        )
        return

    st.divider()
    st.subheader("Analysis Results")

    total_files = results["total_files"]
    duplicate_groups = results["duplicate_groups"]
    duplicate_file_count = results["duplicate_file_count"]

    result_col1, result_col2, result_col3 = st.columns(3)

    with result_col1:
        st.metric("Files Analysed", total_files)

    with result_col2:
        st.metric("Duplicate Groups", len(duplicate_groups))

    with result_col3:
        st.metric("Files in Duplicate Groups", duplicate_file_count)

    if duplicate_groups:
        st.success(
            f"Found {len(duplicate_groups)} exact duplicate group(s)."
        )

        st.subheader("Exact Duplicate Groups")

        for group_name, filenames in duplicate_groups.items():
            with st.expander(
                f"{group_name} — {len(filenames)} matching files",
                expanded=True,
            ):
                for filename in filenames:
                    st.write(f"• {filename}")

                st.caption(
                    "All files in this group have identical SHA-256 hashes."
                )
    else:
        st.info(
            "No exact duplicates were found. "
            "All analysed files have distinct SHA-256 hashes."
        )

    st.divider()
    st.subheader("File Hash Register")

    hash_df = pd.DataFrame(results["hash_rows"])

    display_df = hash_df[
        ["filename", "size_bytes", "sha256"]
    ].copy()

    display_df.columns = [
        "Filename",
        "Size (bytes)",
        "SHA-256",
    ]

    st.dataframe(
        display_df,
        width="stretch",
        hide_index=True,
    )

    csv_data = hash_df[
        ["filename", "size_bytes", "sha256"]
    ].to_csv(index=False).encode("utf-8")

    st.download_button(
        "Download SHA-256 Results (CSV)",
        data=csv_data,
        file_name=f"{selected_case_id}_sha256_analysis.csv",
        mime="text/csv",
        width="stretch",
    )

    st.caption(
        "Forensic note: SHA-256 equality is used here to identify "
        "exact content matches. This result alone does not prove "
        "who created a file, when it was created, or whether it "
        "is authentic."
    )
