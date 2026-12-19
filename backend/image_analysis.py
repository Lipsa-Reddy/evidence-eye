import imagehash
from PIL import Image


def calculate_phash(image_path, hash_size=8):
    """
    Generate a perceptual hash for an image.

    Returns the hash as a hexadecimal string.
    """

    with Image.open(image_path) as image:
        image = image.convert("RGB")
        phash = imagehash.phash(image, hash_size=hash_size)

    return str(phash)