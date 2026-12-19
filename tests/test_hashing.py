import pytest
from pathlib import Path

from backend.hashing import (
    calculate_sha256,
    detect_exact_duplicates
)


def test_identical_files_have_same_hash(tmp_path):
    file1 = tmp_path / "file1.txt"
    file2 = tmp_path / "file2.txt"

    file1.write_text("Evidence Eye testing")
    file2.write_text("Evidence Eye testing")

    assert calculate_sha256(file1) == calculate_sha256(file2)


def test_different_files_have_different_hashes(tmp_path):
    file1 = tmp_path / "file1.txt"
    file2 = tmp_path / "file2.txt"

    file1.write_text("First evidence")
    file2.write_text("Second evidence")

    assert calculate_sha256(file1) != calculate_sha256(file2)


def test_empty_file_hash(tmp_path):
    empty_file = tmp_path / "empty.txt"
    empty_file.write_bytes(b"")

    result = calculate_sha256(empty_file)

    assert result == (
        "e3b0c44298fc1c149afbf4c8996fb924"
        "27ae41e4649b934ca495991b7852b855"
    )


def test_exact_duplicate_detection(tmp_path):
    file1 = tmp_path / "file1.txt"
    file2 = tmp_path / "file2.txt"
    file3 = tmp_path / "file3.txt"

    file1.write_text("Same content")
    file2.write_text("Same content")
    file3.write_text("Different content")

    duplicates = detect_exact_duplicates(
        [file1, file2, file3]
    )

    assert len(duplicates) == 1

    duplicate_files = list(duplicates.values())[0]

    assert len(duplicate_files) == 2


def test_missing_file_is_skipped(tmp_path):
    missing_file = tmp_path / "missing.txt"

    duplicates = detect_exact_duplicates([missing_file])

    assert duplicates == {}