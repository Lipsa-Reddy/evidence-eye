from PIL import Image, ImageDraw

from backend.clustering import (
    group_near_duplicates,
    analyze_image_collection
)


def test_two_images_form_one_cluster():

    pairs = [
        {"image1": "image1.png", "image2": "image2.png"}
    ]

    result = group_near_duplicates(pairs)

    assert len(result) == 1
    assert len(result[0]) == 2


def test_connected_images_form_one_cluster():

    pairs = [
        {"image1": "A.png", "image2": "B.png"},
        {"image1": "B.png", "image2": "C.png"}
    ]

    result = group_near_duplicates(pairs)

    assert len(result) == 1
    assert set(result[0]) == {"A.png", "B.png", "C.png"}


def test_separate_groups_form_separate_clusters():

    pairs = [
        {"image1": "A.png", "image2": "B.png"},
        {"image1": "C.png", "image2": "D.png"}
    ]

    result = group_near_duplicates(pairs)

    assert len(result) == 2


def test_empty_input_returns_empty_list():

    result = group_near_duplicates([])

    assert result == []


def test_integrated_image_analysis(tmp_path):

    # Create first image with a red rectangle
    image1 = Image.new("RGB", (200, 200), "white")
    draw1 = ImageDraw.Draw(image1)
    draw1.rectangle((30, 30, 150, 150), fill="red")

    # Create resized version of the first image
    image2 = Image.new("RGB", (400, 400), "white")
    draw2 = ImageDraw.Draw(image2)
    draw2.rectangle((60, 60, 300, 300), fill="red")

    # Create a visually different image
    image3 = Image.new("RGB", (200, 200), "white")
    draw3 = ImageDraw.Draw(image3)
    draw3.ellipse((30, 30, 170, 170), fill="blue")

    path1 = tmp_path / "image1.png"
    path2 = tmp_path / "image2.png"
    path3 = tmp_path / "image3.png"

    image1.save(path1)
    image2.save(path2)
    image3.save(path3)

    result = analyze_image_collection(
        [path1, path2, path3],
        max_distance=10
    )

    assert result["total_images"] == 3
    assert result["total_clusters"] == 1
    assert len(result["clusters"][0]) == 2