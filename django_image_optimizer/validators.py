from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError


def validate_image_pixels(uploaded_file, max_pixels=40_000_000):
    """Optional validator for model/form fields."""
    uploaded_file.seek(0)
    try:
        with Image.open(uploaded_file) as image:
            if image.width * image.height > max_pixels:
                raise ValidationError("Image dimensions exceed the allowed limit.")
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValidationError("Upload is not a valid image.")
    finally:
        uploaded_file.seek(0)
