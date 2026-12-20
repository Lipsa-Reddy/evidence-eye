
from io import BytesIO

import pytest
from PIL import Image, ImageDraw

from backend.image_analysis import calculate_phash_from_bytes
from backend.similarity import (
    hamming_distance,
    calculate_similarity,
    compare_phashes,
)


def create_test_image():
    """Create a simple test image in memory."""

    image = Image.new("RGB", (200, 200), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((40, 40, 160, 160), fill="black")

    buffer = BytesIO()
    image.save(buffer, format="PNG")

    return buffer.getvalue()


def test_identical_hashes_have_zero_distance():
    assert hamming_distance("abcd", "abcd") == 0


def test_one_bit_difference():
    assert hamming_distance("0000", "0001") == 1


def test_completely_different_small_hashes():
    assert hamming_distance("0000", "ffff") == 16


def test_similarity_percentage():
    assert calculate_similarity("0000", "0001") == 93.75


def test_identical_hashes_have_100_percent_similarity():
    assert calculate_similarity("abcd", "abcd") == 100.0


def test_compare_phashes():
    result = compare_phashes("0000", "0001")

    assert result["hamming_distance"] == 1
    assert result["similarity_percent"] == 93.75


def test_empty_hash_is_rejected():
    with pytest.raises(ValueError):
        hamming_distance("", "abcd")


def test_different_hash_lengths_are_rejected():
    with pytest.raises(ValueError):
        hamming_distance("abcd", "abc")


def test_phash_is_generated_from_image_bytes():
    image_bytes = create_test_image()

    result = calculate_phash_from_bytes(image_bytes)

    assert isinstance(result, str)
    assert len(result) == 16
    assert all(character in "0123456789abcdef" for character in result)


def test_same_image_produces_same_phash():
    image_bytes = create_test_image()

    first_hash = calculate_phash_from_bytes(image_bytes)
    second_hash = calculate_phash_from_bytes(image_bytes)

    assert first_hash == second_hash
