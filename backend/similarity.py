
def hamming_distance(hash1, hash2):
    """
    Calculate the Hamming distance between two hexadecimal hashes.

    A distance of 0 means the hashes are identical.
    A larger distance means more hash bits differ.
    """

    if not isinstance(hash1, str) or not isinstance(hash2, str):
        raise TypeError("Both hashes must be strings.")

    if not hash1 or not hash2:
        raise ValueError("Hashes cannot be empty.")

    try:
        value1 = int(hash1, 16)
        value2 = int(hash2, 16)
    except ValueError as error:
        raise ValueError("Hashes must contain hexadecimal characters.") from error

    if len(hash1) != len(hash2):
        raise ValueError("Hashes must have the same length.")

    bit_length = len(hash1) * 4

    return (value1 ^ value2).bit_count()


def calculate_similarity(hash1, hash2):
    """
    Convert Hamming distance into a percentage similarity score.

    For the default 8x8 pHash, the hash contains 64 bits.
    """

    if not isinstance(hash1, str) or not isinstance(hash2, str):
        raise TypeError("Both hashes must be strings.")

    if not hash1 or not hash2:
        raise ValueError("Hashes cannot be empty.")

    if len(hash1) != len(hash2):
        raise ValueError("Hashes must have the same length.")

    total_bits = len(hash1) * 4
    distance = hamming_distance(hash1, hash2)

    similarity = ((total_bits - distance) / total_bits) * 100

    return round(similarity, 2)


def compare_phashes(hash1, hash2):
    """Return the Hamming distance and similarity percentage."""

    distance = hamming_distance(hash1, hash2)
    similarity = calculate_similarity(hash1, hash2)

    return {
        "hamming_distance": distance,
        "similarity_percent": similarity,
    }


def calculate_hamming_distance(hash1, hash2):
    """Remote-compatible alias for hamming_distance."""

    return hamming_distance(hash1, hash2)


def detect_near_duplicates(image_paths, max_distance=10):
    """
    Find pairs of images whose perceptual hashes are within the
    configured Hamming distance.

    Note: perceptual similarity identifies visually similar candidates
    and does not prove two images are identical or share origin.
    """

    from itertools import combinations
    from backend.image_analysis import calculate_phash

    if not 0 <= max_distance <= 64:
        raise ValueError("max_distance must be between 0 and 64")

    image_hashes = {}

    for image_path in image_paths:
        image_hashes[str(image_path)] = calculate_phash(image_path)

    near_duplicates = []

    for (path1, hash1), (path2, hash2) in combinations(
        image_hashes.items(), 2
    ):
        distance = hamming_distance(hash1, hash2)

        if distance <= max_distance:
            similarity = calculate_similarity(hash1, hash2)
            near_duplicates.append({
                "image1": path1,
                "image2": path2,
                "hamming_distance": distance,
                "hash_similarity": similarity,
                "similarity_percent": similarity,
            })

    return near_duplicates
