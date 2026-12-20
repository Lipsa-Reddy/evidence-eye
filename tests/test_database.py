
import database.database as db


def test_database_initialization(tmp_path, monkeypatch):
    database_file = tmp_path / "test.db"

    monkeypatch.setattr(db, "DATABASE_PATH", database_file)
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)

    db.initialize_database()

    assert database_file.exists()


def test_save_and_get_investigation(tmp_path, monkeypatch):
    monkeypatch.setattr(
        db, "DATABASE_PATH", tmp_path / "test.db"
    )
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)

    db.initialize_database()

    case = {
        "case_id": "EE-TEST-001",
        "title": "Test Investigation",
        "investigator": "Test User",
        "category": "Digital Forensics",
        "created_at": "2026-12-19",
    }

    db.save_investigation(case)

    records = db.get_investigations()

    assert len(records) == 1
    assert records[0]["case_id"] == "EE-TEST-001"
    assert records[0]["title"] == "Test Investigation"


def test_save_and_get_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(
        db, "DATABASE_PATH", tmp_path / "test.db"
    )
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)

    db.initialize_database()

    db.save_investigation({
        "case_id": "EE-TEST-002",
        "title": "Evidence Test",
    })

    db.save_evidence_record({
        "upload_id": "UPLOAD-001",
        "case_id": "EE-TEST-002",
        "filename": "sample.jpg",
        "extension": ".jpg",
        "size": 1024,
    })

    records = db.get_evidence_records("EE-TEST-002")

    assert len(records) == 1
    assert records[0]["filename"] == "sample.jpg"


def test_save_and_get_analysis_history(tmp_path, monkeypatch):
    monkeypatch.setattr(
        db, "DATABASE_PATH", tmp_path / "test.db"
    )
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)

    db.initialize_database()

    db.save_investigation({
        "case_id": "EE-TEST-003",
        "title": "Analysis Test",
    })

    result = {
        "total_files": 2,
        "duplicate_groups": {"Group 1": ["a.txt", "b.txt"]},
    }

    db.save_analysis_run(
        "EE-TEST-003",
        "duplicate",
        result,
    )

    latest = db.get_latest_analysis(
        "EE-TEST-003",
        "duplicate",
    )

    assert latest == result

def test_new_evidence_has_unchecked_integrity_status(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        db, "DATABASE_PATH", tmp_path / "test.db"
    )
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)

    db.initialize_database()

    db.save_investigation({
        "case_id": "EE-TEST-004",
        "title": "Integrity Status Test",
    })

    db.save_evidence_record({
        "upload_id": "UPLOAD-004",
        "case_id": "EE-TEST-004",
        "filename": "evidence.txt",
        "size": 100,
    })

    records = db.get_evidence_records("EE-TEST-004")

    assert records[0]["integrity_status"] == "Not Checked"


def test_update_evidence_integrity_status(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        db, "DATABASE_PATH", tmp_path / "test.db"
    )
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)

    db.initialize_database()

    db.save_investigation({
        "case_id": "EE-TEST-005",
        "title": "Integrity Update Test",
    })

    for upload_id in ("MATCH-001", "MISMATCH-001", "MISSING-001"):
        db.save_evidence_record({
            "upload_id": upload_id,
            "case_id": "EE-TEST-005",
            "filename": f"{upload_id}.txt",
            "size": 100,
        })

    db.update_evidence_integrity_status([
        {"upload_id": "MATCH-001", "status": "MATCH"},
        {"upload_id": "MISMATCH-001", "status": "MISMATCH"},
        {"upload_id": "MISSING-001", "status": "MISSING"},
    ])

    records = {
        record["upload_id"]: record
        for record in db.get_evidence_records("EE-TEST-005")
    }

    assert records["MATCH-001"]["integrity_status"] == "Verified"
    assert records["MISMATCH-001"]["integrity_status"] == "Failed"
    assert records["MISSING-001"]["integrity_status"] == "Failed"