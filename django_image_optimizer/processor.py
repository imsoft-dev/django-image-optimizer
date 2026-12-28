from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

from .conf import get_options


SUPPORTED_FORMATS = {"JPEG", "PNG", "WEBP"}


@dataclass
class OptimizationResult:
    file: ContentFile | None
    original: ContentFile | None
    original_size: int
    optimized_size: int
    output_name: str
    output_format: str | None
    optimized: bool
    skipped_reason: str | None = None


def optimize_uploaded_file(uploaded_file, options=None):
    """Optimize an UploadedFile-like object. Returns a result without mutating it."""
    opts = options or get_options()
    original_size = getattr(uploaded_file, "size", None) or 0
    original_name = getattr(uploaded_file, "name", "upload")
    stem = Path(original_name).stem or "upload"

    if not opts["ENABLED"]:
        return OptimizationResult(None, None, original_size, original_size,
                                  original_name, None, False, "disabled")

    if original_size and original_size > opts["MAX_UPLOAD_SIZE"]:
        return OptimizationResult(None, None, original_size, original_size,
                                  original_name, None, False, "max_upload_size")

    uploaded_file.seek(0)
    original_bytes = uploaded_file.read()
    uploaded_file.seek(0)

    try:
        with Image.open(BytesIO(original_bytes)) as source:
            fmt = (source.format or "").upper()

            if fmt not in SUPPORTED_FORMATS:
                return _skipped(original_size, original_name, "unsupported_format")

            if opts["SKIP_ANIMATED"] and getattr(source, "n_frames", 1) > 1:
                return _skipped(original_size, original_name, "animated")

            if source.width * source.height > opts["MAX_IMAGE_PIXELS"]:
                return _skipped(original_size, original_name, "max_image_pixels")

            image = ImageOps.exif_transpose(source)
            max_w, max_h = opts["MAX_WIDTH"], opts["MAX_HEIGHT"]
            if max_w and max_h:
                image.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)

            output_format = opts["OUTPUT_FORMAT"].upper()
            keep_source_format = output_format in {"AUTO", "ORIGINAL"}
            target = fmt if keep_source_format else output_format
            if target not in {"WEBP", "JPEG", "PNG"}:
                return _skipped(original_size, original_name, "invalid_output_format")

            save_options = {}
            if target == "WEBP":
                if image.mode not in ("RGB", "RGBA", "L"):
                    image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
                save_options.update(quality=opts["WEBP_QUALITY"], method=6)
                extension = ".webp"
            elif target == "JPEG":
                if image.mode not in ("RGB", "L"):
                    if "A" in image.getbands():
                        background = Image.new("RGB", image.size, "white")
                        rgba = image.convert("RGBA")
                        background.paste(rgba, mask=rgba.getchannel("A"))
                        image = background
                    else:
                        image = image.convert("RGB")
                save_options.update(
                    quality=opts["JPEG_QUALITY"],
                    optimize=True,
                    progressive=True,
                )
                extension = ".jpg"
            else:
                if image.mode not in ("RGB", "RGBA", "L", "P"):
                    image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
                save_options.update(optimize=opts["PNG_OPTIMIZE"], compress_level=9)
                extension = ".png"

            if keep_source_format:
                source_extension = Path(original_name).suffix
                valid_extensions = {
                    "JPEG": {".jpg", ".jpeg"},
                    "PNG": {".png"},
                    "WEBP": {".webp"},
                }
                if source_extension.lower() in valid_extensions[fmt]:
                    extension = source_extension


            output = BytesIO()
            image.save(output, format=target, **save_options)
            optimized_bytes = output.getvalue()

    except (
        Image.DecompressionBombError,
        OSError,
        UnidentifiedImageError,
        ValueError,
    ):
        return _skipped(original_size, original_name, "invalid_image")

    # If the optimized version is not smaller, keep the original upload unchanged.
    if len(optimized_bytes) >= len(original_bytes):
        return _skipped(original_size, original_name, "no_size_saving")

    output_name = f"{stem}{extension}"
    original = None
    if opts["KEEP_ORIGINAL"]:
        original = ContentFile(original_bytes, name=Path(original_name).name)

    return OptimizationResult(
        file=ContentFile(optimized_bytes, name=output_name),
        original=original,
        original_size=len(original_bytes),
        optimized_size=len(optimized_bytes),
        output_name=output_name,
        output_format=target,
        optimized=True,
    )


def _skipped(size, name, reason):
    return OptimizationResult(None, None, size, size, name, None, False, reason)
