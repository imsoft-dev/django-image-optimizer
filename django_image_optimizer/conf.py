from django.conf import settings

DEFAULTS = {
    "ENABLED": True,
    "OUTPUT_FORMAT": "AUTO",
    "WEBP_QUALITY": 82,
    "JPEG_QUALITY": 85,
    "PNG_OPTIMIZE": True,
    "MAX_UPLOAD_SIZE": 20 * 1024 * 1024,
    "MAX_IMAGE_PIXELS": 40_000_000,
    "MAX_WIDTH": 1920,
    "MAX_HEIGHT": 1920,
    "SKIP_ANIMATED": True,
    "KEEP_ORIGINAL": True,
    "ONLY_FIELDS": [],
    "EXCLUDE_FIELDS": [],
}


def get_options():
    configured = getattr(settings, "IMAGE_OPTIMIZER", {})
    return {**DEFAULTS, **configured}
