from collections import defaultdict, deque

from backend.similarity import detect_near_duplicates
from backend.file_validation import validate_file


def group_near_duplicates(near_duplicate_pairs):
    """
    Group connected near-duplicate images into clusters.
    """

    adjacency = defaultdict(set)

    for pair in near_duplicate_pairs:
        image1 = pair["image1"]
        image2 = pair["image2"]

        adjacency[image1].add(image2)
        adjacency[image2].add(image1)

    visited = set()
    clusters = []

    for image in adjacency:

        if image in visited:
            continue

        queue = deque([image])
        visited.add(image)

        cluster = []

        while queue:
            current = queue.popleft()
            cluster.append(current)

            for neighbour in adjacency[current]:

                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)

        if len(cluster) >= 2:
            clusters.append(sorted(cluster))

    return clusters


def analyze_image_collection(image_paths, max_distance=10):
    """
    Validate images, detect near duplicates,
    and group connected images into clusters.
    """

    valid_images = []
    rejected_images = []

    for image_path in image_paths:

        validation = validate_file(image_path)

        if validation["valid"] and validation["file_type"] == "image":
            valid_images.append(image_path)

        else:
            rejected_images.append({
                "file_path": str(image_path),
                "errors": validation["errors"]
            })

    pairs = detect_near_duplicates(
        valid_images,
        max_distance=max_distance
    )

    clusters = group_near_duplicates(pairs)

    return {
        "total_images": len(image_paths),
        "valid_images": len(valid_images),
        "rejected_images": rejected_images,
        "near_duplicate_pairs": pairs,
        "clusters": clusters,
        "total_clusters": len(clusters)
    }