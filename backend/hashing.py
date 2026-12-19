import hashlib
from collections import defaultdict
from pathlib import Path
from itertools import combinations
from backend.image_analysis import calculate_phash


def calculate_sha256(file_path):
    """Calculate SHA-256 hash of a file."""

    sha256_hash = hashlib.sha256()

    with open(file_path, "rb") as file:
        while True:
            chunk = file.read(4096)

            if not chunk:
                break

            sha256_hash.update(chunk)

    return sha256_hash.hexdigest()


def detect_exact_duplicates(file_paths):
    """Identify files with identical SHA-256 hashes."""

    hash_groups = defaultdict(list)

    for file_path in file_paths:
        path = Path(file_path)

        if not path.is_file():
            print(f"Skipping invalid file: {path}")
            continue

        file_hash = calculate_sha256(path)
        hash_groups[file_hash].append(str(path))

    duplicates = {}

    for file_hash, files in hash_groups.items():
        if len(files) > 1:
            duplicates[file_hash] = files

    return duplicates