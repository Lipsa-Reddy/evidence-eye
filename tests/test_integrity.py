import pytest

from backend.integrity import (
    create_integrity_record,
    verify_file_integrity
)


def test_unchanged_file_is_verified(tmp_path):

    test_file = tmp_path / "evidence.txt"
    test_file.write_text("Original evidence")

    record = create_integrity_record(test_file)

    result = verify_file_integrity(record)

    assert result["intact"] is True
    assert result["status"] == "UNCHANGED"


def test_modified_file_is_detected(tmp_path):

    test_file = tmp_path / "evidence.txt"
    test_file.write_text("Original evidence")

    record = create_integrity_record(test_file)

    test_file.write_text("Modified evidence")

    result = verify_file_integrity(record)

    assert result["intact"] is False
    assert result["status"] == "MODIFIED"


def test_missing_file_is_detected(tmp_path):

    test_file = tmp_path / "evidence.txt"
    test_file.write_text("Original evidence")

    record = create_integrity_record(test_file)

    test_file.unlink()

    result = verify_file_integrity(record)

    assert result["intact"] is False
    assert result["status"] == "FILE_MISSING"


def test_missing_file_record_creation_raises_error(tmp_path):

    missing_file = tmp_path / "missing.txt"

    with pytest.raises(FileNotFoundError):
        create_integrity_record(missing_file)

def test_integrity_record_contains_sha256(tmp_path):

    from backend.hashing import calculate_sha256

    test_file = tmp_path / "evidence.txt"
    test_file.write_text("Original evidence")

    record = create_integrity_record(test_file)

    assert record["sha256"] == calculate_sha256(test_file)


def test_file_modification_changes_sha256(tmp_path):

    test_file = tmp_path / "evidence.txt"
    test_file.write_text("Original evidence")

    original_record = create_integrity_record(test_file)

    test_file.write_text("Completely different evidence")

    result = verify_file_integrity(original_record)

    assert result["status"] == "MODIFIED"
    assert result["intact"] is False