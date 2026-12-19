from backend.analysis import analyze_collection


def test_analyze_collection_processes_files(tmp_path):

    file1 = tmp_path / "file1.txt"
    file2 = tmp_path / "file2.txt"
    empty_file = tmp_path / "empty.txt"

    file1.write_text("Evidence Eye testing")
    file2.write_text("Evidence Eye testing")
    empty_file.write_bytes(b"")

    results = analyze_collection([
        file1,
        file2,
        empty_file
    ])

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

from backend.analysis import run_and_save_investigation


def test_run_and_save_investigation(tmp_path, monkeypatch):

    import backend.analysis as analysis_module
    import database.database as db

    test_db_path = tmp_path / "integration_test.db"

    monkeypatch.setattr(db, "DATABASE_PATH", test_db_path)

    db.initialize_database()

    file1 = tmp_path / "file1.txt"
    file2 = tmp_path / "file2.txt"

    file1.write_text("Evidence Eye")
    file2.write_text("Evidence Eye")

    result = run_and_save_investigation(
        "Integration Test",
        [file1, file2]
    )

    assert result["investigation_id"] == 1
    assert result["case_name"] == "Integration Test"
    assert result["results"]["total_files"] == 2

    saved = db.get_investigation_by_id(1)

    assert saved["case_name"] == "Integration Test"
    assert saved["results"]["total_files"] == 2


def test_run_and_save_empty_investigation(tmp_path, monkeypatch):

    import database.database as db

    test_db_path = tmp_path / "empty_integration_test.db"

    monkeypatch.setattr(db, "DATABASE_PATH", test_db_path)

    db.initialize_database()

    result = run_and_save_investigation(
        "Empty Case",
        []
    )

    assert result["investigation_id"] == 1
    assert result["results"]["total_files"] == 0