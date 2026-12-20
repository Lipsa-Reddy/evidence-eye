import pytest

import database.database as db
from backend.analysis import analyze_collection, run_and_save_investigation


def test_analyze_collection_processes_files(tmp_path):
    file1 = tmp_path / "file1.txt"
    file2 = tmp_path / "file2.txt"
    empty_file = tmp_path / "empty.txt"

    file1.write_text("Evidence Eye testing")
    file2.write_text("Evidence Eye testing")
    empty_file.write_bytes(b"")

    results = analyze_collection([file1, file2, empty_file])

    assert results["total_files"] == 3
    assert results["valid_files"] == 2
    assert len(results["rejected_files"]) == 1
    assert len(results["exact_duplicates"]) == 1
    assert len(results["metadata"]) == 2
    assert len(results["integrity_records"]) == 2


def test_analyze_collection_with_empty_input():
    results = analyze_collection([])

    assert results["total_files"] == 0
    assert results["valid_files"] == 0
    assert results["rejected_files"] == []
    assert results["exact_duplicates"] == {}
    assert results["metadata"] == []
    assert results["integrity_records"] == []


def test_run_and_save_investigation_local_schema(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DATABASE_PATH", tmp_path / "integration_test.db")
    db.initialize_database()

    file1 = tmp_path / "file1.txt"
    file2 = tmp_path / "file2.txt"
    file1.write_text("Evidence Eye")
    file2.write_text("Evidence Eye")

    result = run_and_save_investigation("Integration Test", [file1, file2])

    assert result["case_id"].startswith("EE-")
    assert result["investigation_id"] == result["case_id"]
    assert result["case_name"] == "Integration Test"
    assert result["results"]["total_files"] == 2

    saved_cases = db.get_investigations()
    assert len(saved_cases) == 1
    assert saved_cases[0]["title"] == "Integration Test"

    dup = db.get_latest_analysis(result["case_id"], "duplicate")
    assert dup["duplicate_file_count"] == 2
    assert len(dup["duplicate_groups"]) == 1

    audit = db.verify_activity_log(result["case_id"])
    assert audit["valid"] is True
    assert audit["status"] == "VALID"


def test_run_and_save_empty_investigation(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DATABASE_PATH", tmp_path / "empty_integration_test.db")
    db.initialize_database()

    result = run_and_save_investigation("Empty Case", [])
    assert result["results"]["total_files"] == 0
    assert db.verify_activity_log(result["case_id"])["status"] == "VALID"


def test_run_and_save_investigation_requires_name(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DATABASE_PATH", tmp_path / "req.db")
    db.initialize_database()

    with pytest.raises(ValueError):
        run_and_save_investigation("", [])
