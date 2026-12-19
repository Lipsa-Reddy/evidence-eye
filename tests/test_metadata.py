import pytest

from backend.metadata import extract_file_metadata


def test_extract_file_metadata(tmp_path):

    test_file = tmp_path / "evidence.txt"
    test_file.write_text("Evidence Eye testing")

    metadata = extract_file_metadata(test_file)

    assert metadata["file_name"] == "evidence.txt"
    assert metadata["file_extension"] == ".txt"
    assert metadata["file_size_bytes"] == 20
    assert metadata["file_path"] == str(test_file.resolve())
    assert len(metadata["sha256"]) == 64


def test_metadata_contains_timestamps(tmp_path):

    test_file = tmp_path / "evidence.txt"
    test_file.write_text("Test evidence")

    metadata = extract_file_metadata(test_file)

    assert metadata["changed_time"] is not None
    assert metadata["modified_time"] is not None
    assert metadata["accessed_time"] is not None


def test_missing_file_raises_error(tmp_path):

    missing_file = tmp_path / "missing.txt"

    with pytest.raises(FileNotFoundError):
        extract_file_metadata(missing_file)


def test_empty_file_metadata(tmp_path):

    test_file = tmp_path / "empty.txt"
    test_file.write_bytes(b"")

    metadata = extract_file_metadata(test_file)

    assert metadata["file_size_bytes"] == 0
    assert len(metadata["sha256"]) == 64

def test_metadata_contains_sha256(tmp_path):

    from backend.metadata import extract_file_metadata
    from backend.hashing import calculate_sha256

    file_path = tmp_path / "evidence.txt"
    file_path.write_text("Evidence Eye")

    metadata = extract_file_metadata(file_path)

    assert metadata["sha256"] == calculate_sha256(file_path)


def test_metadata_contains_absolute_path(tmp_path):

    from backend.metadata import extract_file_metadata

    file_path = tmp_path / "evidence.txt"
    file_path.write_text("Evidence Eye")

    metadata = extract_file_metadata(file_path)

    assert metadata["file_path"] == str(file_path.resolve())