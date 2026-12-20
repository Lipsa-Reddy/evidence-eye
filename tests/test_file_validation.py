from PIL import Image

from backend.file_validation import validate_file


def test_valid_text_file(tmp_path):
    file_path = tmp_path / "evidence.txt"
    file_path.write_text("Evidence Eye test")

    result = validate_file(file_path)

    assert result["valid"] is True
    assert result["file_type"] == "general"


def test_valid_image_file(tmp_path):
    file_path = tmp_path / "evidence.png"
    image = Image.new("RGB", (100, 100), "red")
    image.save(file_path)

    result = validate_file(file_path)

    assert result["valid"] is True
    assert result["file_type"] == "image"


def test_valid_webp_image_file(tmp_path):
    file_path = tmp_path / "evidence.webp"
    image = Image.new("RGB", (100, 100), "green")
    image.save(file_path, format="WEBP")

    result = validate_file(file_path)

    assert result["valid"] is True
    assert result["file_type"] == "image"


def test_missing_file(tmp_path):
    file_path = tmp_path / "missing.txt"
    result = validate_file(file_path)

    assert result["valid"] is False
    assert "File does not exist." in result["errors"]


def test_empty_file(tmp_path):
    file_path = tmp_path / "empty.txt"
    file_path.write_bytes(b"")

    result = validate_file(file_path)

    assert result["valid"] is False
    assert "File is empty." in result["errors"]


def test_corrupted_image(tmp_path):
    file_path = tmp_path / "corrupted.png"
    file_path.write_text("This is not an image")

    result = validate_file(file_path)

    assert result["valid"] is False
    assert result["file_type"] == "image"


def test_directory_is_rejected(tmp_path):
    result = validate_file(tmp_path)

    assert result["valid"] is False
    assert "Path is not a regular file." in result["errors"]
