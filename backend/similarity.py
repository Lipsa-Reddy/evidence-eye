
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
