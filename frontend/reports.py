
import io
import csv
import json
from datetime import datetime, timezone
from xml.sax.saxutils import escape

import pandas as pd
import streamlit as st

from database.database import (
    get_evidence_records,
    get_analysis_history,
    get_activity_logs,
    get_activity_chain_checkpoint,
    get_activity_chain_fingerprint,
    build_signed_checkpoint,
    verify_signed_checkpoint,
    verify_activity_log,
    log_activity,
)

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)


def format_timestamp(value):
    """Format stored timestamps for display."""
    if not value:
        return "Not available"

    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.strftime("%d %b %Y, %H:%M:%S UTC")
    except (ValueError, AttributeError):
        return str(value)


def format_size(size):
    """Convert bytes into a readable size."""
    try:
        size = float(size)
    except (TypeError, ValueError):
        return "Unknown"

    if size < 1024:
        return f"{size:.0f} B"
    if size < 1024 ** 2:
        return f"{size / 1024:.2f} KB"
    if size < 1024 ** 3:
        return f"{size / (1024 ** 2):.2f} MB"

    return f"{size / (1024 ** 3):.2f} GB"


def log_report_activity(case_id, report_format, report_type):
    """Log a report export initiated by the user."""
    log_activity(
        case_id,
        "REPORT_GENERATED",
        f"{report_type} report exported",
        {
            "case_id": case_id,
            "report_format": report_format,
            "report_type": report_type,
        },
    )


def safe_text(value):
    """Safely prepare user-controlled text for ReportLab."""
    if value is None or value == "":
        return "Not provided"

    return escape(str(value))


def build_csv(rows):
    """Build CSV data in memory."""
    if not rows:
        return ""

    output = io.StringIO()
    writer = csv.DictWriter(
        output,
        fieldnames=list(rows[0].keys()),
        extrasaction="ignore",
    )
    writer.writeheader()
    writer.writerows(rows)

    return output.getvalue()

def build_latest_integrity_by_upload(history):
    """Get the latest verification result for each evidence file."""

    latest_results = {}

    for run in history:
        run_data = run.get("results") or {}
        verified_at = run_data.get("verified_at")

        for result in run_data.get("results", []):
            upload_id = result.get("upload_id")

            if not upload_id or upload_id in latest_results:
                continue

            latest_results[upload_id] = {
                "verified_at": verified_at,
                "verification_result": result.get("status", "UNKNOWN"),
            }

    return latest_results

def create_pdf_report(
    case, evidence, duplicate, image, integrity, history, activities,
    audit_verification=None,
):
    """Generate a PDF investigation report in memory."""

    buffer = io.BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title=f"EVIDENCE EYE - {case.get('title', 'Investigation')}",
        author="EVIDENCE EYE",
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        textColor=colors.HexColor("#253858"),
        fontSize=20,
        spaceAfter=8,
    )

    section_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#263f68"),
        spaceBefore=12,
        spaceAfter=7,
    )

    small_style = ParagraphStyle(
        "SmallText",
        parent=styles["BodyText"],
        fontSize=7,
        leading=9,
        wordWrap="CJK",
    )

    story = []

    story.append(Paragraph("EVIDENCE EYE", title_style))
    story.append(
        Paragraph("DIGITAL FORENSICS INVESTIGATION REPORT", styles["Heading3"])
    )
    story.append(Spacer(1, 8))

    story.append(Paragraph("1. Investigation Details", section_style))

    details = [
        ["Field", "Value"],
        ["Case ID", str(case.get("case_id", "N/A"))],
        ["Title", str(case.get("title", "N/A"))],
        ["Investigator", str(case.get("investigator") or "Not provided")],
        ["Reference", str(case.get("reference") or "Not provided")],
        ["Category", str(case.get("category") or "Not provided")],
        ["Status", str(case.get("status") or "Not provided")],
        ["Created At", format_timestamp(case.get("created_at"))],
        ["Description", str(case.get("description") or "Not provided")],
    ]

    table = Table(details, colWidths=[42 * mm, 215 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263f68")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
    ]))
    story.append(table)

    story.append(Paragraph("2. Evidence Inventory", section_style))

    story.append(
        Paragraph(
            f"Total evidence records: {len(evidence)}",
            styles["BodyText"],
        )
    )

    evidence_rows = [[
        "Filename",
        "Extension",
        "Size",
        "SHA-256",
        "Uploaded At",
        "Analysis Status",
        "Integrity Status",
    ]]

    for item in evidence:
        evidence_rows.append([
            Paragraph(safe_text(item.get("filename")), small_style),
            safe_text(item.get("extension")),
            format_size(item.get("size_bytes")),
            Paragraph(safe_text(item.get("sha256")), small_style),
            format_timestamp(item.get("uploaded_at")),
            safe_text(item.get("analysis_status") or "Pending"),
            safe_text(item.get("integrity_status") or "Not Checked"),
        ])

    if len(evidence_rows) == 1:
        evidence_rows.append([
            "No evidence records", "", "", "", "", "", ""
        ])

    table = Table(
        evidence_rows,
        repeatRows=1,
        colWidths=[
            43 * mm,
            18 * mm,
            20 * mm,
            68 * mm,
            38 * mm,
            28 * mm,
            28 * mm,
        ],
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263f68")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(table)

    # ---------------------------------------------------------
    # EVIDENCE TRACEABILITY
    # ---------------------------------------------------------

    story.append(
        Paragraph("2.1 Evidence Traceability", section_style)
    )

    latest_integrity_by_upload = build_latest_integrity_by_upload(
        history
    )

    traceability_rows = [[
        "Evidence ID",
        "Filename",
        "Last Verified",
        "Verification Result",
        "Integrity Status",
    ]]

    for item in evidence:
        verification = latest_integrity_by_upload.get(
            item.get("upload_id"), {}
        )

        traceability_rows.append([
            Paragraph(
                safe_text(item.get("upload_id")),
                small_style,
            ),
            Paragraph(
                safe_text(item.get("filename")),
                small_style,
            ),
            Paragraph(
                safe_text(
                    format_timestamp(verification.get("verified_at"))
                ),
                small_style,
            ),
            safe_text(
                verification.get("verification_result", "Not Verified")
            ),
            safe_text(
                item.get("integrity_status") or "Not Checked"
            ),
        ])

    if len(traceability_rows) == 1:
        traceability_rows.append([
            "No evidence records", "", "", "", ""
        ])

    traceability_table = Table(
        traceability_rows,
        repeatRows=1,
        colWidths=[43 * mm, 48 * mm, 45 * mm, 38 * mm, 38 * mm],
    )

    traceability_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263f68")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))

    story.append(traceability_table)

    story.append(Paragraph("3. Exact Duplicate Analysis", section_style))

    if duplicate:
        story.append(Paragraph(
            f"Files analysed: {duplicate.get('total_files', 0)}",
            styles["BodyText"],
        ))
        story.append(Paragraph(
            f"Files in duplicate groups: "
            f"{duplicate.get('duplicate_file_count', 0)}",
            styles["BodyText"],
        ))

        groups = duplicate.get("duplicate_groups", {})

        if groups:
            for group_name, filenames in groups.items():
                story.append(Paragraph(
                    f"<b>{safe_text(group_name)}</b>: "
                    + ", ".join(safe_text(name) for name in filenames),
                    styles["BodyText"],
                ))
        else:
            story.append(Paragraph(
                "No exact duplicate groups were detected.",
                styles["BodyText"],
            ))

        story.append(Spacer(1, 6))
        story.append(Paragraph("<b>SHA-256 Register</b>", styles["Heading3"]))

        hash_rows = [[
            "Filename",
            "Size",
            "SHA-256",
        ]]

        for item in duplicate.get("hash_rows", []):
            hash_rows.append([
                Paragraph(safe_text(item.get("filename")), small_style),
                format_size(item.get("size_bytes")),
                Paragraph(safe_text(item.get("sha256")), small_style),
            ])

        if len(hash_rows) == 1:
            hash_rows.append(["No hash records", "", ""])

        table = Table(
            hash_rows,
            repeatRows=1,
            colWidths=[65 * mm, 25 * mm, 170 * mm],
        )
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263f68")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(table)
    else:
        story.append(Paragraph(
            "No saved SHA-256 analysis is available for this investigation.",
            styles["BodyText"],
        ))

    story.append(Paragraph("4. Image Similarity Analysis", section_style))

    if image:
        story.append(Paragraph(
            f"Images analysed: {len(image.get('images', []))}",
            styles["BodyText"],
        ))

        comparisons = image.get("comparisons", [])

        story.append(Paragraph(
            f"Image pairs compared: {len(comparisons)}",
            styles["BodyText"],
        ))

        clusters = image.get("clusters", [])
        if clusters:
            story.append(Paragraph(
                f"Similar image clusters: {len(clusters)}",
                styles["BodyText"],
            ))
            for idx, cluster in enumerate(clusters, start=1):
                story.append(Paragraph(
                    f"<b>Cluster {idx}</b>: "
                    + ", ".join(safe_text(name) for name in cluster),
                    small_style,
                ))
            story.append(Spacer(1, 5))

        image_rows = [[
            "Image 1",
            "Image 2",
            "Hamming Distance",
            "Similarity",
        ]]

        for pair in comparisons:
            image_rows.append([
                Paragraph(safe_text(pair.get("image1")), small_style),
                Paragraph(safe_text(pair.get("image2")), small_style),
                str(pair.get("hamming_distance", "N/A")),
                f"{pair.get('similarity_percent', 0):.2f}%",
            ])

        if len(image_rows) == 1:
            image_rows.append(["No comparisons", "", "", ""])

        table = Table(
            image_rows,
            repeatRows=1,
            colWidths=[85 * mm, 85 * mm, 45 * mm, 45 * mm],
        )
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263f68")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(table)
    else:
        story.append(Paragraph(
            "No saved image similarity analysis is available.",
            styles["BodyText"],
        ))

       # ---------------------------------------------------------
    # 5. INTEGRITY VERIFICATION
    # ---------------------------------------------------------

    story.append(
        Paragraph("5. Evidence Integrity Verification", section_style)
    )

    if integrity:
        integrity_results = integrity.get("results", [])

        story.append(Paragraph(
            f"Verification performed: "
            f"{format_timestamp(integrity.get('verified_at'))}",
            styles["BodyText"],
        ))

        story.append(Spacer(1, 5))

        integrity_summary = [
            ["Verification Metric", "Count"],
            ["Total Files", str(integrity.get("total_files", 0))],
            ["MATCH", str(integrity.get("match_count", 0))],
            ["MISMATCH", str(integrity.get("mismatch_count", 0))],
            ["MISSING", str(integrity.get("missing_count", 0))],
            ["ERROR", str(integrity.get("error_count", 0))],
        ]

        summary_table = Table(
            integrity_summary,
            colWidths=[65 * mm, 35 * mm],
        )

        summary_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263f68")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
            ("PADDING", (0, 0), (-1, -1), 5),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))

        story.append(summary_table)
        story.append(Spacer(1, 8))

        integrity_rows = [[
            "Filename",
            "Status",
            "Stored SHA-256",
            "Current SHA-256",
        ]]

        for item in integrity_results:
            integrity_rows.append([
                Paragraph(
                    safe_text(item.get("filename")),
                    small_style,
                ),
                safe_text(item.get("status")),
                Paragraph(
                    safe_text(item.get("expected_sha256")),
                    small_style,
                ),
                Paragraph(
                    safe_text(item.get("actual_sha256")),
                    small_style,
                ),
            ])

        if len(integrity_rows) == 1:
            integrity_rows.append([
                "No verification results",
                "",
                "",
                "",
            ])

        integrity_table = Table(
            integrity_rows,
            repeatRows=1,
            colWidths=[45 * mm, 25 * mm, 95 * mm, 95 * mm],
        )

        integrity_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263f68")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))

        story.append(integrity_table)

    else:
        story.append(Paragraph(
            "No saved integrity verification is available "
            "for this investigation.",
            styles["BodyText"],
        ))

    # ---------------------------------------------------------
    # 6. ANALYSIS HISTORY
    # ---------------------------------------------------------

    story.append(Paragraph("6. Analysis History", section_style))

    history_rows = [[
        "Analysis ID",
        "Type",
        "Created At",
    ]]

    for run in history:
        history_rows.append([
            str(run.get("analysis_id", "N/A")),
            str(run.get("analysis_type", "N/A")),
            format_timestamp(run.get("created_at")),
        ])

    if len(history_rows) == 1:
        history_rows.append(["No analysis history", "", ""])

    table = Table(history_rows, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263f68")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(table)

    # ---------------------------------------------------------
    # 7. FORENSIC ACTIVITY LOG
    # ---------------------------------------------------------

    story.append(Paragraph("7. Forensic Activity Log", section_style))

    activity_rows = [[
        "ID",
        "Event",
        "Description",
        "Timestamp",
        "Previous Hash",
        "Event Hash",
    ]]

    for item in activities:
        activity_rows.append([
            str(item.get("activity_id", "N/A")),
            Paragraph(safe_text(item.get("event_type", "N/A")), small_style),
            Paragraph(safe_text(item.get("description", "N/A")), small_style),
            Paragraph(safe_text(format_timestamp(item.get("created_at"))), small_style),
            Paragraph(safe_text(item.get("previous_hash") or ""), small_style),
            Paragraph(safe_text(item.get("event_hash") or ""), small_style),
        ])

    if len(activity_rows) == 1:
        activity_rows.append(["No activity recorded", "", "", "", "", ""])

    activity_table = Table(
        activity_rows,
        repeatRows=1,
        colWidths=[15 * mm, 32 * mm, 64 * mm, 36 * mm, 60 * mm, 60 * mm],
    )

    activity_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263f68")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))

    story.append(activity_table)
    verification = audit_verification or {
        "valid": False,
        "status": "NOT_VERIFIED",
        "checked_events": 0,
        "total_events": len(activities),
        "failed_activity_id": None,
        "message": "Verification was not performed for this report.",
    }
    if verification.get("total_events", len(activities)) > len(activities):
        story.append(Spacer(1, 4))
        story.append(Paragraph(
            f"Note: Table shows {len(activities)} of "
            f"{verification.get('total_events')} recorded activity events.",
            small_style,
        ))
    story.append(Spacer(1, 10))
    story.append(Paragraph("8. Forensic Audit Integrity Verification", section_style))
    audit_rows = [
        ["Field", "Value"],
        ["Verification Timestamp", datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M:%S UTC")],
        ["Case ID", safe_text(case.get("case_id", "N/A"))],
        ["Total Activity Events", str(verification.get("total_events", len(activities)))],
        ["Chain Status", safe_text(verification.get("status", "NOT_VERIFIED"))],
        ["Checked Events", str(verification.get("checked_events", 0))],
        ["Failed Activity ID", str(verification.get("failed_activity_id") or "None")],
        ["Verification Message", Paragraph(safe_text(verification.get("message", "Not available")), small_style)],
    ]
    audit_table = Table(audit_rows, colWidths=[55 * mm, 212 * mm])
    audit_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263f68")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(audit_table)
    story.append(Spacer(1, 10))
    story.append(Spacer(1, 15))

    story.append(Paragraph(
        "<b>Forensic Interpretation Notice</b>",
        styles["Heading3"],
    ))

    story.append(Paragraph(
        "Matching SHA-256 hashes indicate identical file content. "
        "Perceptual hash similarity identifies visually similar image "
        "candidates and does not establish common origin, authenticity, "
        "or an unaltered history. The activity log hash chain is "
        "tamper-evident, not tamper-proof: someone with full database "
        "access could rewrite the chain, and legacy migration establishes "
        "a new baseline rather than proving historical authenticity. "
        "This report does not constitute legally certified chain of custody. "
        "Findings should be reviewed alongside the original evidence and "
        "other investigative information.",
        styles["BodyText"],
    ))

    story.append(Spacer(1, 15))
    story.append(Paragraph(
        f"Report generated: "
        f"{datetime.now(timezone.utc).strftime('%d %b %Y %H:%M:%S UTC')}",
        styles["Italic"],
    ))

    document.build(story)

    buffer.seek(0)
    return buffer.getvalue()


def render_reports():
    """Render investigation reports and export controls."""

    st.title("Investigation Reports")
    st.markdown(
        "Generate downloadable forensic reports from saved investigation "
        "records and analysis results."
    )

    cases = st.session_state.get("investigations", [])

    if not cases:
        st.warning("Create an investigation before generating a report.")
        return

    case_options = {
        f"{case['case_id']} — {case['title']}": case
        for case in cases
    }

    selected_label = st.selectbox(
        "Select Investigation",
        list(case_options.keys()),
        key="report_case_selector",
    )

    case = case_options[selected_label]
    case_id = case["case_id"]

    try:
        evidence = get_evidence_records(case_id)
        history = get_analysis_history(case_id)
        activities = get_activity_logs(case_id)
        checkpoint = get_activity_chain_checkpoint(case_id)
        audit_fingerprint = get_activity_chain_fingerprint(case_id)
    except Exception as error:
        st.error(f"Could not load investigation records: {error}")
        return

    duplicate = next(
        (
            run["results"]
            for run in history
            if run.get("analysis_type") == "duplicate"
        ),
        None,
    )

    image = next(
        (
            run["results"]
            for run in history
            if run.get("analysis_type") == "image"
        ),
        None,
    )

    integrity = next(
        (
            run["results"]
            for run in history
            if run.get("analysis_type") == "integrity"
        ),
        None,
    )
    st.divider()
    st.subheader("Investigation Summary")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Evidence Files", len(evidence))

    with col2:
        st.metric(
            "Exact Duplicate Groups",
            len((duplicate or {}).get("duplicate_groups", {})),
        )

    with col3:
        st.metric(
            "Image Pairs Compared",
            len((image or {}).get("comparisons", [])),
        )

    with col4:
        st.metric("Analysis Runs", len(history))

    # -----------------------------------------
    # EVIDENCE INTEGRITY SUMMARY
    # -----------------------------------------

    integrity_statuses = [
        item.get("integrity_status") or "Not Checked"
        for item in evidence
    ]

    verified_count = integrity_statuses.count("Verified")
    failed_count = integrity_statuses.count("Failed")
    unchecked_count = integrity_statuses.count("Not Checked")

    st.divider()
    st.subheader("Evidence Integrity Summary")

    integrity_col1, integrity_col2, integrity_col3 = st.columns(3)

    with integrity_col1:
        st.metric("Verified Files", verified_count)

    with integrity_col2:
        st.metric("Failed Files", failed_count)

    with integrity_col3:
        st.metric("Not Checked", unchecked_count)

    st.divider()
    st.subheader("Evidence Register")

    latest_integrity_by_upload = build_latest_integrity_by_upload(
        history
    )
    if evidence:
        evidence_df = pd.DataFrame([
            {
                "Evidence ID": item.get("upload_id"),
                "Filename": item.get("filename"),
                "Extension": item.get("extension"),
                "Size": format_size(item.get("size_bytes")),
                "SHA-256": item.get("sha256") or "Not calculated",
                "Uploaded At": format_timestamp(item.get("uploaded_at")),
                "Analysis Status": item.get("analysis_status") or "Pending",
                "Integrity Status": (
                    item.get("integrity_status") or "Not Checked"
                ),
                "Verification Result": latest_integrity_by_upload.get(
                    item.get("upload_id"), {}
                ).get("verification_result", "Not Verified"),
                "Last Verified": format_timestamp(
                    latest_integrity_by_upload.get(
                        item.get("upload_id"), {}
                    ).get("verified_at")
                ),
            }
            for item in evidence
        ])

        st.dataframe(evidence_df, width="stretch", hide_index=True)

        evidence_csv = evidence_df.to_csv(index=False).encode("utf-8")

        st.download_button(
            "Download Evidence Register (CSV)",
            data=evidence_csv,
            file_name=f"{case_id}_evidence_register.csv",
            mime="text/csv",
            width="stretch",
        )
    else:
        st.info("No evidence records have been uploaded.")

        # ---------------------------------------------------------
    # FORENSIC ACTIVITY LOG
    # ---------------------------------------------------------

    st.divider()
    st.subheader("Forensic Activity Log")

    if activities:
        activity_df = pd.DataFrame([
            {
                "Activity ID": item.get("activity_id"),
                "Event": item.get("event_type"),
                "Description": item.get("description"),
                "Timestamp": format_timestamp(item.get("created_at")),
                "Previous Hash": item.get("previous_hash"),
                "Event Hash": item.get("event_hash"),
                "Details": json.dumps(
                    item.get("details", {}),
                    sort_keys=True,
                    ensure_ascii=False,
                ),
            }
            for item in activities
        ])

        st.dataframe(
            activity_df,
            width="stretch",
            hide_index=True,
        )

        if checkpoint and checkpoint.get("total_events", 0) > len(activities):
            st.caption(
                f"Showing the most recent {len(activities)} of "
                f"{checkpoint['total_events']} activity events. "
                "Verification checks the complete database chain."
            )

        st.download_button(
            "Download Activity Log (CSV)",
            data=activity_df.to_csv(index=False).encode("utf-8"),
            file_name=f"{case_id}_activity_log.csv",
            mime="text/csv",
            on_click=log_report_activity,
            args=(case_id, "CSV", "Activity log"),
            width="stretch",
        )
    else:
        st.info("No activity has been recorded for this investigation.")

    st.divider()
    st.subheader("Forensic Audit Integrity")

    cached_audit = st.session_state.get("audit_verification")
    if (not isinstance(cached_audit, dict) or
            cached_audit.get("case_id") != case_id or
            cached_audit.get("fingerprint") != audit_fingerprint):
        st.session_state.pop("audit_verification", None)
        cached_audit = None

    if st.button("Verify Activity Log", key=f"verify_activity_{case_id}", type="secondary"):
        cached_audit = verify_activity_log(case_id)
        cached_audit["case_id"] = case_id
        cached_audit["fingerprint"] = audit_fingerprint
        st.session_state["audit_verification"] = cached_audit

    if cached_audit:
        status = cached_audit.get("status")
        if status == "VALID":
            st.success(f"{status}: {cached_audit.get('message')}")
        elif status == "EMPTY":
            st.info(f"{status}: {cached_audit.get('message')}")
        elif status in {"HASH_MISMATCH", "CHAIN_BROKEN"}:
            st.error(f"{status}: {cached_audit.get('message')}")
        else:
            st.warning(f"{status}: {cached_audit.get('message')}")
        audit_col1, audit_col2, audit_col3 = st.columns(3)
        with audit_col1:
            st.metric("Total Activity Events", cached_audit.get("total_events", len(activities)))
        with audit_col2:
            st.metric("Verified Events", cached_audit.get("checked_events", 0))
        with audit_col3:
            st.metric("Failed Activity ID", cached_audit.get("failed_activity_id") or "None")
        st.write(cached_audit.get("message", ""))
    else:
        st.info("Run verification to check the complete forensic activity hash chain.")

    with st.expander("External Signed Checkpoint (HMAC-SHA256)"):
        st.caption(
            "Sign and store a checkpoint outside SQLite to detect full-chain rewrites. "
            "Your signing key is never saved to the database or activity log."
        )
        export_col, verify_col = st.columns(2)
        with export_col:
            st.markdown("**Export Signed Checkpoint**")
            export_key = st.text_input(
                "Signing Key (kept only in memory)",
                type="password",
                key=f"checkpoint_export_key_{case_id}",
            )
            if st.button(
                "Prepare Signed Checkpoint",
                key=f"prepare_checkpoint_{case_id}",
                width="stretch",
            ):
                try:
                    manifest = build_signed_checkpoint(case_id, export_key)
                    st.session_state["signed_checkpoint_export"] = {
                        "case_id": case_id,
                        "fingerprint": audit_fingerprint,
                        "json_bytes": json.dumps(
                            manifest, indent=2, sort_keys=True
                        ).encode("utf-8"),
                    }
                    st.success("Signed checkpoint ready for download.")
                except ValueError as error:
                    st.session_state.pop("signed_checkpoint_export", None)
                    st.error(str(error))

            prepared = st.session_state.get("signed_checkpoint_export")
            if (prepared and
                    prepared.get("case_id") == case_id and
                    prepared.get("fingerprint") == audit_fingerprint):
                st.download_button(
                    "Download Signed Checkpoint (JSON)",
                    data=prepared["json_bytes"],
                    file_name=f"{case_id}_audit_checkpoint.json",
                    mime="application/json",
                    key=f"download_checkpoint_{case_id}",
                    width="stretch",
                )

        with verify_col:
            st.markdown("**Verify Against Signed Checkpoint**")
            uploaded_manifest = st.file_uploader(
                "Upload Checkpoint JSON",
                type=["json"],
                key=f"checkpoint_upload_{case_id}",
            )
            verify_key = st.text_input(
                "Verification Key",
                type="password",
                key=f"checkpoint_verify_key_{case_id}",
            )
            if st.button(
                "Verify Checkpoint",
                key=f"verify_checkpoint_{case_id}",
                width="stretch",
                disabled=uploaded_manifest is None,
            ):
                try:
                    manifest_data = json.loads(
                        uploaded_manifest.getvalue().decode("utf-8")
                    )
                except (UnicodeDecodeError, json.JSONDecodeError):
                    st.error("Uploaded file is not valid UTF-8 JSON.")
                else:
                    cp_result = verify_signed_checkpoint(
                        case_id, manifest_data, verify_key
                    )
                    cp_status = cp_result.get("status")
                    if cp_status == "VALID":
                        st.success(f"{cp_status}: {cp_result.get('message')}")
                    elif cp_status == "VALID_WITH_NEW_EVENTS":
                        st.info(f"{cp_status}: {cp_result.get('message')}")
                    elif cp_status in {"SIGNATURE_INVALID", "CHECKPOINT_MISMATCH"}:
                        st.error(f"{cp_status}: {cp_result.get('message')}")
                    else:
                        st.warning(f"{cp_status}: {cp_result.get('message')}")

    st.divider()
    st.subheader("Analysis Findings")

    if duplicate:
        st.markdown("**SHA-256 Exact Duplicate Analysis**")
        st.write(
            f"Files analysed: {duplicate.get('total_files', 0)}"
        )
        st.write(
            f"Duplicate groups: "
            f"{len(duplicate.get('duplicate_groups', {}))}"
        )

        if duplicate.get("hash_rows"):
            hash_df = pd.DataFrame(duplicate["hash_rows"])
            st.dataframe(hash_df, width="stretch", hide_index=True)

            st.download_button(
                "Download SHA-256 Register (CSV)",
                data=hash_df.to_csv(index=False).encode("utf-8"),
                file_name=f"{case_id}_sha256_register.csv",
                mime="text/csv",
                width="stretch",
            )
    else:
        st.info("No saved SHA-256 analysis is available.")

    if image:
        st.markdown("**pHash Image Similarity Analysis**")

        comparisons = image.get("comparisons", [])

        if comparisons:
            comparison_df = pd.DataFrame(comparisons)
            st.dataframe(
                comparison_df,
                width="stretch",
                hide_index=True,
            )

            st.download_button(
                "Download Image Comparisons (CSV)",
                data=comparison_df.to_csv(index=False).encode("utf-8"),
                file_name=f"{case_id}_image_comparisons.csv",
                mime="text/csv",
                width="stretch",
            )
        else:
            st.info("No image pairs were recorded.")

        clusters = image.get("clusters", [])
        if clusters:
            st.markdown("**Similar Image Clusters**")
            for idx, cluster in enumerate(clusters, start=1):
                st.write(f"• **Cluster {idx}**: " + ", ".join(cluster))
    else:
        st.info("No saved image similarity analysis is available.")

        # ---------------------------------------------------------
    # INTEGRITY VERIFICATION FINDINGS
    # ---------------------------------------------------------

    st.divider()
    st.subheader("Evidence Integrity Verification")

    if integrity:
        st.caption(
            f"Last verified: "
            f"{format_timestamp(integrity.get('verified_at'))}"
        )

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric(
                "MATCH",
                integrity.get("match_count", 0),
            )

        with col2:
            st.metric(
                "MISMATCH",
                integrity.get("mismatch_count", 0),
            )

        with col3:
            st.metric(
                "MISSING",
                integrity.get("missing_count", 0),
            )

        with col4:
            st.metric(
                "ERROR",
                integrity.get("error_count", 0),
            )

        integrity_results = integrity.get("results", [])

        if integrity_results:
            integrity_df = pd.DataFrame([
                {
                    "Filename": item.get("filename"),
                    "Status": item.get("status"),
                    "Stored SHA-256": item.get("expected_sha256"),
                    "Current SHA-256": item.get("actual_sha256"),
                }
                for item in integrity_results
            ])

            st.dataframe(
                integrity_df,
                width="stretch",
                hide_index=True,
            )

            st.download_button(
                "Download Integrity Verification (CSV)",
                data=integrity_df.to_csv(index=False).encode("utf-8"),
                file_name=f"{case_id}_integrity_verification.csv",
                mime="text/csv",
                width="stretch",
            )
        else:
            st.info("No individual integrity results are available.")

    else:
        st.info(
            "No saved integrity verification is available. "
            "Run Integrity Verification first."
        )

    st.divider()
    st.subheader("Analysis History")

    if history:
        history_df = pd.DataFrame([
            {
                "Analysis ID": run.get("analysis_id"),
                "Analysis Type": run.get("analysis_type"),
                "Created At": format_timestamp(run.get("created_at")),
            }
            for run in history
        ])

        st.dataframe(history_df, width="stretch", hide_index=True)
    else:
        st.info("No analysis runs have been recorded.")

    st.divider()
    st.subheader("Export Complete Investigation Report")

    st.caption(
        "The PDF uses saved database records and the latest available "
        "analysis results. It does not rerun forensic analysis."
    )

    try:
        pdf_bytes = create_pdf_report(
            case,
            evidence,
            duplicate,
            image,
            integrity,
            history,
            activities,
            st.session_state.get("audit_verification")
            if (st.session_state.get("audit_verification") or {}).get("case_id") == case_id
            else None,
        )

        st.download_button(
            "Download Complete Forensic Report (PDF)",
            data=pdf_bytes,
            file_name=f"{case_id}_forensic_report.pdf",
            mime="application/pdf",
            type="primary",
            width="stretch",
            on_click=log_report_activity,
            args=(case_id, "PDF", "Complete forensic"),
        )

        st.success("PDF report generated successfully.")
    except Exception as error:
        st.error(f"PDF generation failed: {error}")
