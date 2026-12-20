
import io
import csv
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from backend.integrity import verify_evidence_records
from database.database import (
    get_evidence_records,
    get_analysis_history,
    save_analysis_run,
    update_evidence_integrity_status,
    log_activity,
)
from frontend.upload_evidence import resolve_storage_path


def format_timestamp(value):
    """Format a stored UTC timestamp for display."""

    if not value:
        return "Not available"

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
        return parsed.strftime("%d %b %Y, %H:%M:%S UTC")
    except (ValueError, AttributeError):
        return str(value)


def build_integrity_csv(results, verified_at=None):
    """Build a downloadable CSV integrity register."""

    if not results:
        return ""

    output = io.StringIO()

    fieldnames = [
        "upload_id",
        "filename",
        "size_bytes",
        "expected_sha256",
        "actual_sha256",
        "status",
        "error",
        "verified_at",
    ]

    writer = csv.DictWriter(
        output,
        fieldnames=fieldnames,
        extrasaction="ignore",
    )

    writer.writeheader()
    writer.writerows(
        {
            **result,
            "verified_at": verified_at,
        }
        for result in results
    )

    return output.getvalue()


def count_status(results, status):
    """Count results with a particular verification status."""

    return sum(
        1 for result in results
        if result.get("status") == status
    )


def render_integrity_verification():
    """Render the evidence integrity verification interface."""

    st.title("Evidence Integrity Verification")

    st.caption(
        "Verify that stored evidence files remain unchanged "
        "using their original SHA-256 fingerprints."
    )

    investigations = st.session_state.get("investigations", [])

    if not investigations:
        st.info(
            "No investigations found. Create an investigation "
            "before verifying evidence."
        )
        return

    case_options = {
        f"{case.get('title', 'Untitled')} "
        f"({case.get('case_id', '')})": case
        for case in investigations
    }

    selected_label = st.selectbox(
        "Select Investigation",
        list(case_options.keys()),
        key="integrity_case_selector",
    )

    selected_case = case_options[selected_label]
    case_id = selected_case["case_id"]

    st.divider()

    evidence_records = get_evidence_records(case_id)

    if not evidence_records:
        st.warning(
            "No evidence files have been uploaded to this investigation."
        )
        return

    st.subheader("Evidence Overview")

    total_files = len(evidence_records)
    stored_hashes = sum(
        1 for record in evidence_records
        if record.get("sha256")
    )

    col1, col2, col3 = st.columns(3)

    col1.metric("Evidence Files", total_files)
    col2.metric("Recorded SHA-256 Hashes", stored_hashes)
    col3.metric(
        "Files Without Recorded Hash",
        total_files - stored_hashes,
    )

    st.caption(
        "Verification reads the stored files and does not modify "
        "their contents."
    )

    if st.button(
        "Verify Evidence Integrity",
        type="primary",
        width="stretch",
    ):
        with st.spinner("Recalculating SHA-256 hashes..."):
            results = verify_evidence_records(
                evidence_records,
                resolve_storage_path,
            )

            verification_run = {
                "case_id": case_id,
                "verified_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "total_files": len(results),
                "match_count": count_status(results, "MATCH"),
                "mismatch_count": count_status(results, "MISMATCH"),
                "missing_count": count_status(results, "MISSING"),
                "error_count": count_status(results, "ERROR"),
                "results": results,
            }

            save_analysis_run(
                case_id,
                "integrity",
                verification_run,
            )
            update_evidence_integrity_status(results)
            
            log_activity(
                case_id,
                "INTEGRITY_VERIFICATION",
                "Evidence integrity verification completed.",
                {
                    "case_id": case_id,
                    "total_files": len(results),
                    "match_count": verification_run["match_count"],
                    "mismatch_count": verification_run["mismatch_count"],
                    "missing_count": verification_run["missing_count"],
                    "error_count": verification_run["error_count"],
                },
            )

            failed_files = (
                verification_run["mismatch_count"]
                + verification_run["missing_count"]
                + verification_run["error_count"]
            )
            if failed_files > 0:
                log_activity(
                    case_id,
                    "INTEGRITY_FAILURE",
                    "One or more evidence integrity checks failed.",
                    {
                        "case_id": case_id,
                        "failed_files": failed_files,
                        "mismatch_count": verification_run["mismatch_count"],
                        "missing_count": verification_run["missing_count"],
                        "error_count": verification_run["error_count"],
                    },
                )
            st.success("Evidence integrity verification completed.")

    # Load the latest saved verification, including after app restart.
    history = get_analysis_history(case_id, "integrity")

    if not history:
        st.info(
            "No integrity verification has been performed for this "
            "investigation yet."
        )
        return

    latest_run = history[0]["results"]
    results = latest_run.get("results", [])

    st.divider()
    st.subheader("Latest Verification Results")

    st.caption(
        f"Last verified: "
        f"{format_timestamp(latest_run.get('verified_at'))}"
    )

    match_count = count_status(results, "MATCH")
    mismatch_count = count_status(results, "MISMATCH")
    missing_count = count_status(results, "MISSING")
    error_count = count_status(results, "ERROR")

    metric_columns = st.columns(4)

    metric_columns[0].metric("MATCH", match_count)
    metric_columns[1].metric("MISMATCH", mismatch_count)
    metric_columns[2].metric("MISSING", missing_count)
    metric_columns[3].metric("ERROR", error_count)

    if mismatch_count:
        st.error(
            f"{mismatch_count} evidence file(s) do not match "
            "their originally recorded SHA-256 hash."
        )

    if missing_count:
        st.warning(
            f"{missing_count} evidence file(s) could not be found."
        )

    if error_count:
        st.warning(
            f"{error_count} evidence file(s) could not be verified "
            "because of a storage or validation error."
        )

    if results:
        display_rows = []

        for result in results:
            display_rows.append({
                "Filename": result.get("filename", "Unknown"),
                "Status": result.get("status", "ERROR"),
                "Size (bytes)": result.get("size_bytes", 0),
                "Original SHA-256": (
                    result.get("expected_sha256") or "Unavailable"
                ),
                "Current SHA-256": (
                    result.get("actual_sha256") or "Unavailable"
                ),
                "Error": result.get("error", ""),
            })

        dataframe = pd.DataFrame(display_rows)

        st.dataframe(
            dataframe,
            width="stretch",
            hide_index=True,
        )

        st.download_button(
            label="Download Integrity CSV",
            data=build_integrity_csv(
    results,
    latest_run.get("verified_at"),
),
            file_name=f"integrity_report_{case_id}.csv",
            mime="text/csv",
            width="stretch",
        )

    st.divider()
    st.subheader("Verification History")

    if history:
        history_rows = []

        for run in history:
            run_results = run["results"]

            history_rows.append({
                "Verified At": format_timestamp(
                    run_results.get("verified_at")
                ),
                "Total Files": run_results.get("total_files", 0),
                "MATCH": run_results.get("match_count", 0),
                "MISMATCH": run_results.get("mismatch_count", 0),
                "MISSING": run_results.get("missing_count", 0),
                "ERROR": run_results.get("error_count", 0),
            })

        st.dataframe(
            pd.DataFrame(history_rows),
            width="stretch",
            hide_index=True,
        )
