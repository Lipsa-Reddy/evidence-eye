from backend.file_validation import validate_file
from backend.hashing import detect_exact_duplicates
from backend.metadata import extract_file_metadata
from backend.integrity import create_integrity_record
from backend.clustering import analyze_image_collection
from database.database import save_investigation


def analyze_collection(file_paths, max_distance=10):
    """
    Run the complete EVIDENCE EYE analysis pipeline.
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
                "errors": validation["errors"]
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

    # Step 5: Analyze images
    image_analysis = analyze_image_collection(
        valid_images,
        max_distance=max_distance
    )

    return {
        "total_files": len(file_paths),
        "valid_files": len(valid_files),
        "rejected_files": rejected_files,
        "exact_duplicates": exact_duplicates,
        "metadata": metadata,
        "integrity_records": integrity_records,
        "image_analysis": image_analysis
    }


def run_and_save_investigation(case_name, file_paths, max_distance=10):
    """
    Analyze a collection and save its results in SQLite.
    """

    results = analyze_collection(
        file_paths,
        max_distance=max_distance
    )

    investigation_id = save_investigation(
        case_name,
        results
    )

    return {
        "investigation_id": investigation_id,
        "case_name": case_name,
        "results": results
    }