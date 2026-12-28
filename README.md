# django-image-optimizer

A reusable Django app for validating and optimizing uploaded images before a view or DRF serializer processes them.

## Features

- Multipart upload middleware for Django forms, admin and DRF.
- Multipart `PUT` and `PATCH` uploads are parsed so DRF receives the optimized files.
- JPEG, PNG and WebP input support.
- Preserves the uploaded format and extension by default; other output formats are configurable.
- EXIF orientation correction.
- Animated images are skipped by default.
- Pixel and byte-size limits.
- Keeps the original upload bytes attached to the in-memory upload object when `KEEP_ORIGINAL=True`.
- Only replaces the upload when the optimized file is smaller.

> Important: `KEEP_ORIGINAL` retains the original bytes on the in-memory uploaded-file object as `image_optimizer_original`. It does not automatically write a backup file to permanent storage. Your view/model must explicitly save that backup if required.

## Install

```bash
pip install django-image-optimizer
```

Pillow requires native image libraries for some optional formats. This package currently uses Pillow's built-in JPEG, PNG and WebP support.

## Configure

Add middleware after Django's authentication/session middleware and before middleware that accesses `request.POST` or `request.FILES`:

```python
MIDDLEWARE = [
    # ...
    "django_image_optimizer.middleware.ImageCompressionMiddleware",
    # ...
]

IMAGE_OPTIMIZER = {
    "ENABLED": True,
    "OUTPUT_FORMAT": "AUTO",       # AUTO/ORIGINAL preserves input format; WEBP/JPEG/PNG overrides it
    "WEBP_QUALITY": 82,
    "JPEG_QUALITY": 85,
    "PNG_OPTIMIZE": True,
    "MAX_UPLOAD_SIZE": 20 * 1024 * 1024,
    "MAX_IMAGE_PIXELS": 40_000_000,
    "MAX_WIDTH": 1920,              # None disables resizing
    "MAX_HEIGHT": 1920,
    "SKIP_ANIMATED": True,
    "KEEP_ORIGINAL": True,
    "ONLY_FIELDS": [],              # e.g. ["image", "photo"]; empty = all image uploads
    "EXCLUDE_FIELDS": [],
}
```

For DRF, use `MultiPartParser` / `FormParser`. The middleware runs when Django parses multipart data and before the view function executes. It does not process raw JSON/base64 uploads or files saved outside an HTTP request.

## Use the processor directly

```python
from django_image_optimizer.processor import optimize_uploaded_file

result = optimize_uploaded_file(uploaded_file)

if result.optimized:
    print(result.original_size, result.optimized_size, result.output_name)
    # result.file is a ContentFile
```

## Save an original backup

When `KEEP_ORIGINAL=True`, middleware attaches a `ContentFile` as
`uploaded_file.image_optimizer_original`. Save it explicitly if your model has
a backup field:

```python
from django.core.files.base import ContentFile

upload = request.FILES["image"]
instance.image = upload

original = getattr(upload, "image_optimizer_original", None)
if original:
    instance.original_image.save(
        original.name,
        original,
        save=False,
    )

instance.save()
```

The backup field must exist on your model, for example:

```python
original_image = models.ImageField(
    upload_to="image_originals/",
    blank=True,
    null=True,
)
```

## Middleware behavior and caveats

- The middleware accesses `request.FILES`, so Django has parsed the multipart request by the time compression runs.
- Django's upload handlers run earlier. Do not try to change `request.upload_handlers` from this middleware.
- Files over the configured byte or pixel limits are left untouched; enforce upload limits separately at the web server and application validation layers.
- This is synchronous processing and consumes request-worker CPU/memory. For very large images or high traffic, move processing to a background job or use a dedicated upload pipeline.
- The package does not replace content-type validation, malware scanning, authorization, or secure media-serving configuration.
