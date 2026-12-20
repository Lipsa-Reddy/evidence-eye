
from itertools import combinations
from io import BytesIO

import pandas as pd
import streamlit as st
from PIL import Image, UnidentifiedImageError

from backend.clustering import group_near_duplicates
from backend.image_analysis import calculate_phash_from_bytes
from backend.similarity import compare_phashes

from database.database import (
    get_latest_analysis,
    save_analysis_run,
    log_activity,
)

from frontend.upload_evidence import load_persisted_evidence


IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".bmp",
    ".gif",
    ".tif",
    ".tiff",
}


def analyse_images(image_uploads):
    """
    Calculate pHash for uploaded images and compare every unique pair.

    Image bytes are retained temporarily for previews. They are not
    included in the database result.
    """

    image_records = []
    errors = []

    for record in image_uploads:
        filename = record["filename"]

        try:
            image_bytes = record["content"]

            with Image.open(BytesIO(image_bytes)) as image:
                image.load()
                width, height = image.size
                image_format = image.format or "Unknown"

            phash = calculate_phash_from_bytes(image_bytes)

            image_records.append({
                "upload_id": record["upload_id"],
                "filename": filename,
                "size": record["size"],
                "content": image_bytes,
                "width": width,
                "height": height,
                "format": image_format,
                "phash": phash,
            })

        except (UnidentifiedImageError, OSError, ValueError) as error:
            errors.append({
                "filename": filename,
                "error": str(error),
            })

    comparisons = []

    for image1, image2 in combinations(image_records, 2):
        result = compare_phashes(
            image1["phash"],
            image2["phash"],
        )

        comparisons.append({
            "image1_id": image1["upload_id"],
            "image2_id": image2["upload_id"],
            "image1": image1["filename"],
            "image2": image2["filename"],
            "hamming_distance": result["hamming_distance"],
            "similarity_percent": result["similarity_percent"],
        })

    comparisons.sort(
        key=lambda item: item["similarity_percent"],
        reverse=True,
    )

    return {
        "images": image_records,
        "comparisons": comparisons,
        "errors": errors,
    }


def make_persistent_image_results(results, case_id, threshold=85):
    """
    Remove raw image bytes before saving the result to SQLite.
    Keep only JSON-serializable metadata, comparison values, and clusters.
    """

    persistent_images = []

    for image in results["images"]:
        persistent_images.append({
            "upload_id": image["upload_id"],
            "filename": image["filename"],
            "size": image["size"],
            "width": image["width"],
            "height": image["height"],
            "format": image["format"],
            "phash": image["phash"],
        })

    candidate_pairs = [
        pair for pair in results["comparisons"]
        if pair["similarity_percent"] >= threshold
    ]
    clusters = group_near_duplicates(candidate_pairs)

    return {
        "case_id": case_id,
        "images": persistent_images,
        "comparisons": results["comparisons"],
        "clusters": clusters,
        "errors": results["errors"],
    }


def restore_image_results(saved_results, case_uploads):
    """
    Reconnect persisted image metadata to original evidence bytes
    using upload IDs.
    """

    if not saved_results:
        return None

    upload_lookup = {
        record["upload_id"]: record
        for record in case_uploads
    }

    restored_images = []

    for saved_image in saved_results.get("images", []):
        image = dict(saved_image)

        original_record = upload_lookup.get(
            image["upload_id"]
        )

        image["content"] = (
            original_record.get("content")
            if original_record
            else None
        )

        restored_images.append(image)

    return {
        "case_id": saved_results.get("case_id"),
        "images": restored_images,
        "comparisons": saved_results.get("comparisons", []),
        "clusters": saved_results.get("clusters", []),
        "errors": saved_results.get("errors", []),
    }


def render_image_comparison():
    """Render the persistent pHash-based image comparison interface."""

    st.title("Image Comparison")

    st.markdown(
        "Compare uploaded images using perceptual hashing (pHash) "
        "and Hamming distance."
    )

    st.info(
        "pHash identifies visually similar image candidates. "
        "A high similarity score does not prove that images have "
        "the same source, history, or authenticity. Review the "
        "original images before drawing conclusions."
    )

    if "investigations" not in st.session_state:
        st.session_state.investigations = []

    # Load evidence from disk after an application restart.
    if "evidence_uploads" not in st.session_state:
        st.session_state.evidence_uploads = load_persisted_evidence()

    cases = st.session_state.investigations
    uploads = st.session_state.evidence_uploads

    if not cases:
        st.warning("Create an investigation before comparing images.")

        st.button(
            "Go to New Investigation",
            type="primary",
            on_click=lambda: st.session_state.update(
                {"current_page": "New Investigation"}
            ),
        )
        return

    case_options = {
        f"{case['case_id']} — {case['title']}": case["case_id"]
        for case in cases
    }

    selected_label = st.selectbox(
        "Select investigation",
        list(case_options.keys()),
        key="image_comparison_case",
    )

    selected_case_id = case_options[selected_label]

    all_case_images = [
        item for item in uploads
        if item["case_id"] == selected_case_id
        and item["extension"].lower() in IMAGE_EXTENSIONS
    ]

    case_uploads = [
        item for item in all_case_images
        if isinstance(item.get("content"), bytes)
    ]

    st.divider()
    st.subheader("Image Evidence")

    st.metric("Uploaded Images", len(all_case_images))

    if not all_case_images:
        st.warning(
            "No supported images were found in this investigation."
        )

        st.button(
            "Go to Upload Evidence",
            on_click=lambda: st.session_state.update(
                {"current_page": "Upload Evidence"}
            ),
        )
        return

    missing_count = len(all_case_images) - len(case_uploads)

    if missing_count:
        st.warning(
            f"{missing_count} image file(s) could not be read from "
            "storage and cannot be included in a new analysis."
        )

    st.caption(
        "Supported formats: JPG, JPEG, PNG, WEBP, BMP, GIF, TIF and TIFF."
    )

    threshold = st.slider(
        "Similarity candidate threshold (%)",
        min_value=50,
        max_value=100,
        value=85,
        step=1,
        help=(
            "Pairs at or above this hash-bit similarity score "
            "will be highlighted as candidates for manual review."
        ),
    )

    # Retrieve the latest saved result from SQLite.
    try:
        saved_results = get_latest_analysis(
            selected_case_id,
            "image",
        )
    except Exception as error:
        st.error(f"Could not load saved image analysis: {error}")
        saved_results = None

    results = restore_image_results(
        saved_results,
        all_case_images,
    )

    if len(case_uploads) >= 2:
        st.write(
            f"**{len(case_uploads)} readable images** will produce "
            f"**{len(case_uploads) * (len(case_uploads) - 1) // 2} "
            "unique pair comparisons**."
        )

        if st.button(
            "Run Image Similarity Analysis",
            type="primary",
            width="stretch",
            key="run_image_similarity",
        ):
            try:
                with st.spinner(
                    "Calculating pHash and comparing images..."
                ):
                    new_results = analyse_images(case_uploads)

                persistent_results = make_persistent_image_results(
                    new_results,
                    selected_case_id,
                    threshold=threshold,
                )

                # Store JSON-safe results in SQLite.
                save_analysis_run(
                    selected_case_id,
                    "image",
                    persistent_results,
                )

                log_activity(
                    selected_case_id,
                    "IMAGE_ANALYSIS",
                    "Image similarity analysis completed.",
                    {
                        "case_id": selected_case_id,
                        "analysis_type": "perceptual_hash",
                        "images_analysed": len(persistent_results["images"]),
                        "pairs_compared": len(persistent_results["comparisons"]),
                        "candidate_pairs": sum(
                            1
                            for pair in persistent_results["comparisons"]
                            if pair["similarity_percent"] >= threshold
                        ),
                        "clusters_found": len(persistent_results["clusters"]),
                        "error_count": len(persistent_results["errors"]),
                    },
                )

                results = {
                    **new_results,
                    "clusters": persistent_results["clusters"],
                }

                st.success(
                    "Image similarity analysis completed and saved."
                )

            except Exception as error:
                st.error(f"Image analysis failed: {error}")
                return

    else:
        st.warning(
            "At least two readable images are required to run "
            "a new comparison."
        )

    if not results:
        st.caption(
            "Run the analysis to view image comparisons."
        )
        return

    images = results["images"]
    comparisons = results["comparisons"]
    errors = results["errors"]

    st.divider()
    st.subheader("Analysis Summary")

    candidate_pairs = [
        pair for pair in comparisons
        if pair["similarity_percent"] >= threshold
    ]

    metric1, metric2, metric3 = st.columns(3)

    with metric1:
        st.metric("Images Analysed", len(images))

    with metric2:
        st.metric("Pairs Compared", len(comparisons))

    with metric3:
        st.metric("Similarity Candidates", len(candidate_pairs))

    if errors:
        with st.expander(
            f"Files that could not be analysed ({len(errors)})"
        ):
            for item in errors:
                st.write(
                    f"**{item['filename']}**: {item['error']}"
                )

    if not comparisons:
        st.info("No image pairs were available for comparison.")
        return

    st.divider()
    st.subheader("Similarity Results")

    filtered_pairs = [
        pair for pair in comparisons
        if pair["similarity_percent"] >= threshold
    ]

    clusters = group_near_duplicates(filtered_pairs)
    if clusters:
        st.divider()
        st.subheader("Similar Image Clusters")
        st.caption(
            "Connected groups of visually similar images at or above the "
            "selected threshold. Clusters indicate visual similarity candidates, "
            "not identical files or shared origin."
        )
        for index, cluster in enumerate(clusters, start=1):
            with st.expander(f"Cluster {index} — {len(cluster)} images", expanded=True):
                for filename in cluster:
                    st.write(f"• {filename}")

    image_lookup = {
        image["upload_id"]: image
        for image in images
    }

    if filtered_pairs:
        st.success(
            f"Found {len(filtered_pairs)} candidate pair(s) "
            f"at or above {threshold}% similarity."
        )

        for index, pair in enumerate(filtered_pairs, start=1):
            with st.container(border=True):
                st.markdown(
                    f"**Candidate {index}: "
                    f"{pair['image1']} ↔ {pair['image2']}**"
                )

                first_image = image_lookup.get(pair["image1_id"])
                second_image = image_lookup.get(pair["image2_id"])

                left, right = st.columns(2)

                with left:
                    if first_image and first_image.get("content") is not None:
                        try:
                            st.image(
                                first_image["content"],
                                caption=first_image["filename"],
                                width="stretch",
                            )
                        except (UnidentifiedImageError, OSError, ValueError):
                            st.warning(
                                "Image preview unavailable (file may be corrupted or modified)."
                            )
                    else:
                        st.warning("Original image is unavailable.")

                with right:
                    if second_image and second_image.get("content") is not None:
                        try:
                            st.image(
                                second_image["content"],
                                caption=second_image["filename"],
                                width="stretch",
                            )
                        except (UnidentifiedImageError, OSError, ValueError):
                            st.warning(
                                "Image preview unavailable (file may be corrupted or modified)."
                            )
                    else:
                        st.warning("Original image is unavailable.")

                score_col, distance_col = st.columns(2)

                with score_col:
                    st.metric(
                        "Hash-bit Similarity",
                        f"{pair['similarity_percent']:.2f}%",
                    )

                with distance_col:
                    st.metric(
                        "Hamming Distance",
                        pair["hamming_distance"],
                    )

                if first_image and second_image:
                    st.caption(
                        f"pHash 1: {first_image['phash']}  \n"
                        f"pHash 2: {second_image['phash']}"
                    )

    else:
        st.info(
            f"No pairs reached the selected {threshold}% threshold. "
            "You can lower the threshold to review more candidates."
        )

    st.divider()
    st.subheader("All Pair Comparisons")

    comparison_df = pd.DataFrame(comparisons)

    display_df = comparison_df[
        [
            "image1",
            "image2",
            "hamming_distance",
            "similarity_percent",
        ]
    ].copy()

    display_df.columns = [
        "Image 1",
        "Image 2",
        "Hamming Distance",
        "Similarity (%)",
    ]

    st.dataframe(
        display_df,
        width="stretch",
        hide_index=True,
    )

    csv_data = comparison_df.to_csv(
        index=False
    ).encode("utf-8")

    st.download_button(
        "Download Image Comparison Results (CSV)",
        data=csv_data,
        file_name=f"{selected_case_id}_image_comparison.csv",
        mime="text/csv",
        width="stretch",
    )

    st.divider()
    st.subheader("Image Hash Register")

    hash_df = pd.DataFrame([
        {
            "Filename": image["filename"],
            "Dimensions": f"{image['width']} × {image['height']}",
            "Format": image["format"],
            "pHash": image["phash"],
        }
        for image in images
    ])

    st.dataframe(
        hash_df,
        width="stretch",
        hide_index=True,
    )
