from PIL import Image, ImageDraw

from backend.image_analysis import calculate_phash
from backend.similarity import (
    calculate_hamming_distance,
    calculate_similarity
)

import pytest

from backend.similarity import detect_near_duplicates

def test_identical_images_have_same_phash(tmp_path):
    image = Image.new("RGB", (200, 200), "white")

    image_path1 = tmp_path / "image1.png"
    image_path2 = tmp_path / "image2.png"

    image.save(image_path1)
    image.save(image_path2)

    hash1 = calculate_phash(image_path1)
    hash2 = calculate_phash(image_path2)

    assert hash1 == hash2


def test_phash_returns_16_hex_characters(tmp_path):
    image = Image.new("RGB", (200, 200), "blue")
    image_path = tmp_path / "image.png"

    image.save(image_path)

    result = calculate_phash(image_path)

    assert len(result) == 16


def test_identical_hashes_have_zero_distance():
    hash_value = "0000000000000000"

    distance = calculate_hamming_distance(
        hash_value,
        hash_value
    )

    assert distance == 0


def test_one_bit_difference_has_distance_one():
    hash1 = "0000000000000000"
    hash2 = "0000000000000001"

    distance = calculate_hamming_distance(hash1, hash2)

    assert distance == 1


def test_identical_hashes_have_100_similarity():
    hash_value = "abcdef0123456789"

    similarity = calculate_similarity(
        hash_value,
        hash_value
    )

    assert similarity == 100.0

def test_near_duplicate_detection_finds_matching_images(tmp_path):
    image1 = Image.new("RGB", (200, 200), "white")
    image2 = Image.new("RGB", (400, 400), "white")

    path1 = tmp_path / "image1.png"
    path2 = tmp_path / "image2.png"

    image1.save(path1)
    image2.save(path2)

    results = detect_near_duplicates(
        [path1, path2],
        max_distance=10
    )

    assert len(results) == 1
    assert results[0]["hamming_distance"] == 0


def test_max_distance_includes_all_pairs(tmp_path):
    paths = []

    for index, color in enumerate(["red", "green", "blue"]):
        image = Image.new("RGB", (100, 100), color)
        path = tmp_path / f"image{index}.png"
        image.save(path)
        paths.append(path)

    results = detect_near_duplicates(
        paths,
        max_distance=64
    )

    assert len(results) == 3


def test_invalid_distance_threshold_raises_error():
    with pytest.raises(ValueError):
        detect_near_duplicates([], max_distance=65)