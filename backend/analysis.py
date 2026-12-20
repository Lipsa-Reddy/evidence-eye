import uuid
from datetime import datetime, timezone
from pathlib import Path

from backend.clustering import analyze_image_collection
from backend.file_validation import validate_file
from backend.hashing import detect_exact_duplicates
from backend.integrity import create_integrity_record
from backend.metadata import extract_file_metadata
from database.database import (
    current_timestamp,
    log_activity,
    save_analysis_run,
    save_investigation,
)


def analyze_collection(file_paths, max_distance=10):
    """
    Run the complete EVIDENCE EYE analysis pipeline across file paths.
    """

    valid_files = []
    valid_images = []
    rejected_files = []

    # Step 1: Validate all files
    for file_path in file_paths:
        validation = validate_file(file_path)

        if validation["valid"]:
            valid_files.append(file_path)

            if validation["file_type"] == "image":
                valid_images.append(file_path)
        else:
            rejected_files.append({
                "file_path": str(file_path),
                "errors": validation["errors"],
            })

    # Step 2: Detect exact duplicates
    exact_duplicates = detect_exact_duplicates(valid_files)

    # Step 3: Extract metadata
    metadata = [
        extract_file_metadata(file_path)
        for file_path in valid_files
    ]

    # Step 4: Create integrity records
    integrity_records = [
        create_integrity_record(file_path)
        for file_path in valid_files
    ]

    # Step 5: Analyze images and cluster near-duplicates
    image_analysis = analyze_image_collection(
        valid_images,
        max_distance=max_distance,
    )

    return {
        "total_files": len(file_paths),
        "valid_files": len(valid_files),
        "rejected_files": rejected_files,
        "exact_duplicates": exact_duplicates,
        "metadata": metadata,
        "integrity_records": integrity_records,
        "image_analysis": image_analysis,
    }


def run_and_save_investigation(
    case_name,
    file_paths,
    max_distance=10,
    case_id=None,
    investigator="System Pipeline",
    category="General Evidence",
    description=None,
):
    """
    Analyze a collection and persist the investigation and analysis runs using
    the local normalized SQLite schema (without storing raw file bytes).
    """

    if not case_name or not str(case_name).strip():
        raise ValueError("case_name is required.")

    results = analyze_collection(
        file_paths,
        max_distance=max_distance,
    )

    resolved_case_id = case_id or (
        "EE-"
        + datetime.now(timezone.utc).strftime("%Y%m%d")
        + "-"
        + uuid.uuid4().hex[:6].upper()
    )

    case_record = {
        "case_id": resolved_case_id,
        "title": str(case_name).strip(),
        "investigator": investigator,
        "category": category,
        "status": "Active",
        "description": description or f"Automated pipeline analysis for {case_name}.",
        "created_at": current_timestamp(),
    }

    save_investigation(case_record)
    log_activity(
        resolved_case_id,
        "INVESTIGATION_CREATED",
        f"Investigation '{case_record['title']}' was created.",
        {
            "case_id": resolved_case_id,
            "title": case_record["title"],
            "category": category,
            "source": "backend.analysis",
        },
    )

    duplicate_groups = {
        f"Group {idx}": [Path(p).name for p in paths]
        for idx, paths in enumerate(results["exact_duplicates"].values(), start=1)
    }
    hash_rows = [
        {
            "filename": item["file_name"],
            "size_bytes": item["file_size_bytes"],
            "sha256": item["sha256"],
        }
        for item in results["metadata"]
    ]
    duplicate_payload = {
        "case_id": resolved_case_id,
        "hash_rows": hash_rows,
        "duplicate_groups": duplicate_groups,
        "total_files": results["valid_files"],
        "duplicate_file_count": sum(len(g) for g in duplicate_groups.values()),
    }
    save_analysis_run(resolved_case_id, "duplicate", duplicate_payload)
    log_activity(
        resolved_case_id,
        "DUPLICATE_ANALYSIS",
        "Exact duplicate analysis completed.",
        {
            "case_id": resolved_case_id,
            "analysis_type": "sha256_exact_duplicate",
            "total_files": duplicate_payload["total_files"],
            "duplicate_file_count": duplicate_payload["duplicate_file_count"],
            "duplicate_groups": len(duplicate_groups),
        },
    )

    image_pairs = [
        {
            "image1": Path(pair["image1"]).name,
            "image2": Path(pair["image2"]).name,
            "hamming_distance": pair["hamming_distance"],
            "similarity_percent": pair["similarity_percent"],
        }
        for pair in results["image_analysis"]["near_duplicate_pairs"]
    ]
    image_clusters = [
        [Path(p).name for p in cluster]
        for cluster in results["image_analysis"]["clusters"]
    ]
    image_payload = {
        "case_id": resolved_case_id,
        "images": [],
        "comparisons": image_pairs,
        "clusters": image_clusters,
        "errors": results["image_analysis"]["rejected_images"],
    }
    save_analysis_run(resolved_case_id, "image", image_payload)
    log_activity(
        resolved_case_id,
        "IMAGE_ANALYSIS",
        "Image similarity analysis completed.",
        {
            "case_id": resolved_case_id,
            "analysis_type": "perceptual_hash",
            "images_analysed": results["image_analysis"]["valid_images"],
            "pairs_compared": len(image_pairs),
            "clusters_found": len(image_clusters),
        },
    )

    return {
        "case_id": resolved_case_id,
        "investigation_id": resolved_case_id,
        "case_name": case_record["title"],
        "results": results,
    }
