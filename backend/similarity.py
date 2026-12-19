import imagehash


def calculate_hamming_distance(hash1, hash2):
    """
    Calculate the Hamming Distance between two perceptual hashes.
    """

    hash1 = imagehash.hex_to_hash(hash1)
    hash2 = imagehash.hex_to_hash(hash2)

    return hash1 - hash2


def calculate_similarity(hash1, hash2):
    """
    Calculate a normalized similarity score from 0 to 100.
    """

    hash1 = imagehash.hex_to_hash(hash1)
    hash2 = imagehash.hex_to_hash(hash2)

    total_bits = hash1.hash.size
    distance = hash1 - hash2

    similarity = ((total_bits - distance) / total_bits) * 100

    return round(similarity, 2)

from itertools import combinations
from backend.image_analysis import calculate_phash


def detect_near_duplicates(image_paths, max_distance=10):
    """
    Find pairs of images whose perceptual hashes
    are within the configured Hamming distance.
    """

    if not 0 <= max_distance <= 64:
        raise ValueError("max_distance must be between 0 and 64")

    image_hashes = {}

    # Generate perceptual hashes
    for image_path in image_paths:
        image_hashes[str(image_path)] = calculate_phash(image_path)

    near_duplicates = []

    # Compare every unique pair
    for (path1, hash1), (path2, hash2) in combinations(
        image_hashes.items(), 2
    ):

        distance = calculate_hamming_distance(hash1, hash2)

        if distance <= max_distance:
            similarity = calculate_similarity(hash1, hash2)

            near_duplicates.append({
                "image1": path1,
                "image2": path2,
                "hamming_distance": distance,
                "hash_similarity": similarity
            })

    return near_duplicates