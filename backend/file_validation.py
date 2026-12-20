from pathlib import Path
from PIL import Image, UnidentifiedImageError


IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".gif",
    ".tiff",
    ".tif",
}


def validate_file(file_path):
    """
    Validate a file before forensic analysis.

    All non-empty regular files can be used for exact
    duplicate detection.

    Supported image files are additionally checked
    before perceptual image analysis.
    """

    path = Path(file_path)

    if not path.exists():
        return {
            "valid": False,
            "file_path": str(path),
            "file_type": "unknown",
            "errors": ["File does not exist."],
        }

    if not path.is_file():
        return {
            "valid": False,
            "file_path": str(path),
            "file_type": "unknown",
            "errors": ["Path is not a regular file."],
        }

    if path.stat().st_size == 0:
        return {
            "valid": False,
            "file_path": str(path),
            "file_type": "unknown",
            "errors": ["File is empty."],
        }

    extension = path.suffix.lower()

    if extension in IMAGE_EXTENSIONS:
        try:
            with Image.open(path) as image:
                image.verify()

            return {
                "valid": True,
                "file_path": str(path),
                "file_type": "image",
                "errors": [],
            }

        except (UnidentifiedImageError, OSError, ValueError):
            return {
                "valid": False,
                "file_path": str(path),
                "file_type": "image",
                "errors": ["Invalid or corrupted image."],
            }

    return {
        "valid": True,
        "file_path": str(path),
        "file_type": "general",
        "errors": [],
    }
