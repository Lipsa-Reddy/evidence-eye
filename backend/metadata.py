import os
from pathlib import Path
from datetime import datetime, timezone

from backend.hashing import calculate_sha256


def extract_file_metadata(file_path):
    """
    Extract basic metadata and SHA-256 hash from a file.
    """

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    file_stats = os.stat(path)

    metadata = {
        "file_name": path.name,
        "file_extension": path.suffix.lower(),
        "file_path": str(path.resolve()),
        "file_size_bytes": file_stats.st_size,

        "changed_time": datetime.fromtimestamp(
            file_stats.st_ctime, timezone.utc
        ).isoformat(),

        "modified_time": datetime.fromtimestamp(
            file_stats.st_mtime, timezone.utc
        ).isoformat(),

        "accessed_time": datetime.fromtimestamp(
            file_stats.st_atime, timezone.utc
        ).isoformat(),

        "sha256": calculate_sha256(path)
    }

    return metadata