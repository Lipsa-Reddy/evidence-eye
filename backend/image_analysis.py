
from io import BytesIO
from pathlib import Path

import imagehash
from PIL import Image


def calculate_phash(image_source, hash_size=8):
    """
    Calculate a perceptual hash for an image.

    image_source may be:
    - A filesystem path
    - A bytes object containing image data

    Returns a hexadecimal pHash string.
    """

    if isinstance(image_source, bytes):
        image_file = Image.open(BytesIO(image_source))
    else:
        image_file = Image.open(Path(image_source))

    with image_file:
        image_file.load()
        normalized_image = image_file.convert("RGB")
        perceptual_hash = imagehash.phash(
            normalized_image,
            hash_size=hash_size,
        )

    return str(perceptual_hash)


def calculate_phash_from_bytes(image_bytes, hash_size=8):
    """Calculate pHash directly from uploaded image bytes."""

    if not isinstance(image_bytes, bytes):
        raise TypeError("image_bytes must be bytes.")

    return calculate_phash(image_bytes, hash_size=hash_size)
