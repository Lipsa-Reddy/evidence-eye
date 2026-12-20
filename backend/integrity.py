
"""Verify the integrity of stored digital evidence using SHA-256."""

import hmac
import re
from pathlib import Path

from backend.hashing import calculate_sha256


SHA256_PATTERN = re.compile(r"^[a-fA-F0-9]{64}$")


def create_integrity_record(file_path):
    """
    Capture the initial SHA-256 hash of a file as a verification baseline.
    """

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    return {
        "file_path": str(path.resolve()),
        "sha256": calculate_sha256(path),
    }


def verify_file_integrity(file_path, expected_sha256):
    """
    Compare a stored evidence file's current SHA-256 with its
    originally recorded SHA-256.

    Returns MATCH, MISMATCH, or MISSING.
    Does not modify the evidence file.
    """

    path = Path(file_path)

    if not path.is_file():
        return {
            "status": "MISSING",
            "expected_sha256": expected_sha256,
            "actual_sha256": None,
        }

    if (
        not isinstance(expected_sha256, str)
        or not SHA256_PATTERN.fullmatch(expected_sha256)
    ):
        raise ValueError("A valid 64-character SHA-256 hash is required.")

    actual_sha256 = calculate_sha256(path)

    status = (
        "MATCH"
        if hmac.compare_digest(
            actual_sha256.lower(),
            expected_sha256.lower(),
        )
        else "MISMATCH"
    )

    return {
        "status": status,
        "expected_sha256": expected_sha256.lower(),
        "actual_sha256": actual_sha256,
    }


def verify_evidence_records(evidence_records, resolve_path):
    """
    Verify a collection of evidence records.

    resolve_path must safely resolve each record's storage_path.
    """

    results = []

    for record in evidence_records:
        storage_path = record.get("storage_path")
        expected_sha256 = record.get("sha256")

        result = {
            "upload_id": record.get("upload_id"),
            "filename": record.get("filename", "Unknown"),
            "size_bytes": record.get("size_bytes", record.get("size", 0)),
            "expected_sha256": expected_sha256,
            "actual_sha256": None,
            "status": "MISSING",
        }

        if storage_path:
            try:
                file_path = resolve_path(storage_path)
                verification = verify_file_integrity(
                    file_path,
                    expected_sha256,
                )
                result.update(verification)

            except (OSError, ValueError) as error:
                result["status"] = "ERROR"
                result["error"] = str(error)

        results.append(result)

    return results
