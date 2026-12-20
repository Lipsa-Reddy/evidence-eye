from PIL import Image, ImageDraw

from backend.clustering import analyze_image_collection, group_near_duplicates
from backend.similarity import calculate_hamming_distance, detect_near_duplicates


def test_two_images_form_one_cluster():
    pairs = [{"image1": "image1.png", "image2": "image2.png"}]
    result = group_near_duplicates(pairs)

    assert len(result) == 1
    assert len(result[0]) == 2


def test_connected_images_form_one_cluster():
    pairs = [
        {"image1": "A.png", "image2": "B.png"},
        {"image1": "B.png", "image2": "C.png"},
    ]
    result = group_near_duplicates(pairs)

    assert len(result) == 1
    assert set(result[0]) == {"A.png", "B.png", "C.png"}


def test_separate_groups_form_separate_clusters():
    pairs = [
        {"image1": "A.png", "image2": "B.png"},
        {"image1": "C.png", "image2": "D.png"},
    ]
    result = group_near_duplicates(pairs)

    assert len(result) == 2


def test_empty_input_returns_empty_list():
    assert group_near_duplicates([]) == []


def test_calculate_hamming_distance_alias():
    assert calculate_hamming_distance("0000", "0001") == 1


def test_integrated_image_analysis(tmp_path):
    image1 = Image.new("RGB", (200, 200), "white")
    ImageDraw.Draw(image1).rectangle((30, 30, 150, 150), fill="red")

    image2 = Image.new("RGB", (400, 400), "white")
    ImageDraw.Draw(image2).rectangle((60, 60, 300, 300), fill="red")

    image3 = Image.new("RGB", (200, 200), "white")
    ImageDraw.Draw(image3).ellipse((30, 30, 170, 170), fill="blue")

    path1 = tmp_path / "image1.png"
    path2 = tmp_path / "image2.png"
    path3 = tmp_path / "image3.png"
    image1.save(path1)
    image2.save(path2)
    image3.save(path3)

    pairs = detect_near_duplicates([path1, path2, path3], max_distance=10)
    assert len(pairs) >= 1
    assert "hash_similarity" in pairs[0]
    assert "similarity_percent" in pairs[0]

    result = analyze_image_collection([path1, path2, path3], max_distance=10)
    assert result["total_images"] == 3
    assert result["total_clusters"] == 1
    assert len(result["clusters"][0]) == 2
