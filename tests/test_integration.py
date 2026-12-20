import io
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw
from pypdf import PdfReader
from streamlit.testing.v1 import AppTest

import database.database as db
import frontend.upload_evidence as upload_mod
from backend.integrity import create_integrity_record, verify_evidence_records
from frontend.duplicate_analysis import analyse_case_files
from frontend.image_comparison import analyse_images, make_persistent_image_results
from frontend.reports import build_csv, create_pdf_report


class FakeUploadedFile:
    """Minimal Streamlit UploadedFile stub for isolated tests."""

    def __init__(self, name, content):
        self.name = name
        self._content = content
        self.size = len(content)

    def getvalue(self):
        return self._content


def make_image_bytes(color, shape="rect", size=(200, 200)):
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    if shape == "rect":
        margin = (size[0] // 5, size[1] // 5, size[0] * 4 // 5, size[1] * 4 // 5)
        draw.rectangle(margin, fill=color)
    else:
        margin = (size[0] // 5, size[1] // 5, size[0] * 4 // 5, size[1] * 4 // 5)
        draw.ellipse(margin, fill=color)
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def test_upload_validation_rejects_corrupted_image(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(upload_mod, "DATA_DIR", tmp_path)
    monkeypatch.setattr(upload_mod, "EVIDENCE_STORAGE_DIR", tmp_path / "evidence")

    corrupt = FakeUploadedFile("fake.png", b"not actually a png")
    valid, message = upload_mod.validate_file(corrupt)
    assert valid is False
    assert "corrupted" in message.lower() or "invalid" in message.lower()

    good = FakeUploadedFile("real.png", make_image_bytes("red"))
    valid_good, _ = upload_mod.validate_file(good)
    assert valid_good is True


def test_full_forensic_workflow_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DATABASE_PATH", tmp_path / "e2e.db")
    monkeypatch.setattr(upload_mod, "DATA_DIR", tmp_path)
    monkeypatch.setattr(upload_mod, "EVIDENCE_STORAGE_DIR", tmp_path / "evidence")
    db.initialize_database()

    case = {
        "case_id": "EE-E2E-001",
        "title": "End-to-End Integration Case",
        "investigator": "Lead Examiner",
        "category": "Image Evidence",
        "status": "Active",
        "description": "Full pipeline verification",
        "created_at": "2026-12-20T00:00:00+00:00",
    }
    db.save_investigation(case)
    db.log_activity(case["case_id"], "INVESTIGATION_CREATED", "Case created", {"case_id": case["case_id"]})

    # 1. Upload evidence: two exact duplicate images + one resized visually similar image + one distinct
    img_red = make_image_bytes("red", "rect", (200, 200))
    img_red_resized = make_image_bytes("red", "rect", (400, 400))
    img_blue_circle = make_image_bytes("blue", "ellipse", (200, 200))

    rec1 = upload_mod.save_uploaded_evidence(case["case_id"], FakeUploadedFile("red_a.png", img_red))
    rec2 = upload_mod.save_uploaded_evidence(case["case_id"], FakeUploadedFile("red_copy.png", img_red))
    rec3 = upload_mod.save_uploaded_evidence(case["case_id"], FakeUploadedFile("red_resized.png", img_red_resized))
    rec4 = upload_mod.save_uploaded_evidence(case["case_id"], FakeUploadedFile("blue.png", img_blue_circle))

    # Original files exist safely and match baseline record hashes.
    records = db.get_evidence_records(case["case_id"])
    assert len(records) == 4
    baseline = create_integrity_record(upload_mod.resolve_storage_path(rec1["storage_path"]))
    assert baseline["sha256"] == rec1["sha256"]

    # 2. Exact duplicate analysis (red_a and red_copy only — NOT red_resized!)
    dup_results = analyse_case_files([rec1, rec2, rec3, rec4])
    assert dup_results["total_files"] == 4
    assert len(dup_results["duplicate_groups"]) == 1
    assert dup_results["duplicate_file_count"] == 2
    db.save_analysis_run(case["case_id"], "duplicate", dup_results)
    db.log_activity(
        case["case_id"],
        "DUPLICATE_ANALYSIS",
        "Exact duplicate analysis completed.",
        {"case_id": case["case_id"], "total_files": 4, "duplicate_groups": 1},
    )

    # 3. Perceptual image comparison & clustering
    raw_img = analyse_images([rec1, rec2, rec3, rec4])
    persistent_img = make_persistent_image_results(raw_img, case["case_id"], threshold=85)
    assert len(persistent_img["comparisons"]) == 6
    assert len(persistent_img["clusters"]) >= 1
    assert len(persistent_img["clusters"][0]) >= 3
    db.save_analysis_run(case["case_id"], "image", persistent_img)
    db.log_activity(
        case["case_id"],
        "IMAGE_ANALYSIS",
        "Image similarity analysis completed.",
        {"case_id": case["case_id"], "clusters_found": len(persistent_img["clusters"])},
    )

    # 4. Integrity verification: MATCH initially
    match_results = verify_evidence_records(records, upload_mod.resolve_storage_path)
    assert all(r["status"] == "MATCH" for r in match_results)
    db.update_evidence_integrity_status(match_results)
    assert all(r["integrity_status"] == "Verified" for r in db.get_evidence_records(case["case_id"]))

    # Simulate file tampering (MISMATCH) and missing file (MISSING) on temp copies only.
    tampered_path = upload_mod.resolve_storage_path(rec2["storage_path"])
    tampered_path.write_bytes(b"corrupted bytes")
    missing_path = upload_mod.resolve_storage_path(rec4["storage_path"])
    missing_path.unlink()

    post_tamper = verify_evidence_records(
        db.get_evidence_records(case["case_id"]),
        upload_mod.resolve_storage_path,
    )
    statuses = {r["filename"]: r["status"] for r in post_tamper}
    assert statuses["red_a.png"] == "MATCH"
    assert statuses["red_copy.png"] == "MISMATCH"
    assert statuses["blue.png"] == "MISSING"
    db.update_evidence_integrity_status(post_tamper)
    db.save_analysis_run(
        case["case_id"],
        "integrity",
        {
            "case_id": case["case_id"],
            "verified_at": "2026-12-20T00:01:00+00:00",
            "total_files": 4,
            "match_count": 2,
            "mismatch_count": 1,
            "missing_count": 1,
            "error_count": 0,
            "results": post_tamper,
        },
    )
    db.log_activity(case["case_id"], "INTEGRITY_VERIFICATION", "Integrity check done", {"case_id": case["case_id"]})
    db.log_activity(case["case_id"], "INTEGRITY_FAILURE", "Failures detected", {"case_id": case["case_id"]})

    # 5. Activity log hash chain & CSV / PDF report export
    audit = db.verify_activity_log(case["case_id"])
    assert audit["valid"] is True
    assert audit["status"] == "VALID"

    activities = db.get_activity_logs(case["case_id"])
    csv_out = build_csv(activities)
    assert "previous_hash" in csv_out and "event_hash" in csv_out

    pdf_bytes = create_pdf_report(
        case,
        db.get_evidence_records(case["case_id"]),
        db.get_latest_analysis(case["case_id"], "duplicate"),
        db.get_latest_analysis(case["case_id"], "image"),
        db.get_latest_analysis(case["case_id"], "integrity"),
        db.get_analysis_history(case["case_id"]),
        activities,
        audit,
    )
    text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf_bytes)).pages)
    assert "Similar image clusters" in text
    assert "Forensic Audit Integrity Verification" in text
    assert "VALID" in text

    # 6. Path traversal prevention
    try:
        upload_mod.resolve_storage_path("../../etc/passwd")
        assert False, "Expected ValueError for path traversal"
    except ValueError:
        pass

    # 7. Streamlit AppTest across all 8 pages (simulates fresh restart reading SQLite)
    at = AppTest.from_file(db.PROJECT_ROOT / "app.py")
    at.run()
    assert not at.exception
    for page in (
        "Dashboard",
        "New Investigation",
        "Upload Evidence",
        "Duplicate Analysis",
        "Image Comparison",
        "Integrity Verification",
        "Analytics",
        "Reports",
    ):
        at.sidebar.radio[0].set_value(page).run()
        assert not at.exception, f"Exception on {page}: {at.exception}"
