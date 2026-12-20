
import hashlib

from backend.integrity import (
    verify_file_integrity,
    verify_evidence_records,
)


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def test_integrity_match(tmp_path):
    file_path = tmp_path / "evidence.txt"
    content = b"Original evidence"
    file_path.write_bytes(content)

    result = verify_file_integrity(
        file_path,
        sha256(content),
    )

    assert result["status"] == "MATCH"
    assert result["actual_sha256"] == sha256(content)


def test_integrity_mismatch(tmp_path):
    file_path = tmp_path / "evidence.txt"
    file_path.write_bytes(b"Modified evidence")

    result = verify_file_integrity(
        file_path,
        sha256(b"Original evidence"),
    )

    assert result["status"] == "MISMATCH"


def test_integrity_missing(tmp_path):
    file_path = tmp_path / "missing.txt"

    result = verify_file_integrity(
        file_path,
        sha256(b"Original evidence"),
    )

    assert result["status"] == "MISSING"
    assert result["actual_sha256"] is None


def test_invalid_expected_hash(tmp_path):
    file_path = tmp_path / "evidence.txt"
    file_path.write_bytes(b"Evidence")

    try:
        verify_file_integrity(file_path, "invalid-hash")
        assert False, "Expected ValueError"
    except ValueError:
        pass


def test_verify_evidence_records(tmp_path):
    file_path = tmp_path / "evidence.txt"
    content = b"Original evidence"
    file_path.write_bytes(content)

    records = [
        {
            "upload_id": "test123",
            "filename": "evidence.txt",
            "storage_path": "evidence.txt",
            "sha256": sha256(content),
            "size_bytes": len(content),
        }
    ]

    results = verify_evidence_records(
        records,
        lambda relative_path: tmp_path / relative_path,
    )

    assert len(results) == 1
    assert results[0]["status"] == "MATCH"
    assert results[0]["filename"] == "evidence.txt"
