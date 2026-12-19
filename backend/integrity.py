from pathlib import Path

from backend.hashing import calculate_sha256


def create_integrity_record(file_path):
    """
    Capture the initial SHA-256 hash of a file.
    This can be used as a baseline for later verification.
    """

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    return {
        "file_path": str(path.resolve()),
        "sha256": calculate_sha256(path)
    }


def verify_file_integrity(integrity_record):
    """
    Compare the current file hash with its recorded baseline.
    """

    path = Path(integrity_record["file_path"])

    if not path.is_file():
        return {
            "file_path": str(path),
            "intact": False,
            "status": "FILE_MISSING"
        }

    current_hash = calculate_sha256(path)

    if current_hash == integrity_record["sha256"]:
        return {
            "file_path": str(path),
            "intact": True,
            "status": "UNCHANGED"
        }

    return {
        "file_path": str(path),
        "intact": False,
        "status": "MODIFIED"
    }