from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart
from PIL import Image

from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request

from .middleware import ImageCompressionMiddleware
from .processor import optimize_uploaded_file


def make_image(fmt="JPEG", size=(1200, 800), color="red"):
    buffer = BytesIO()
    Image.new("RGB", size, color).save(buffer, format=fmt)
    return SimpleUploadedFile(
        "sample." + fmt.lower(),
        buffer.getvalue(),
        content_type="image/" + fmt.lower(),
    )


class ProcessorTests(SimpleTestCase):
    @override_settings(IMAGE_OPTIMIZER={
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
    })
    def test_auto_output_keeps_source_format_and_extension(self):
        cases = (
            ("JPEG", "subject.JPEG", {"quality": 100, "subsampling": 0}),
            ("PNG", "diagram.png", {"compress_level": 0}),
            ("WEBP", "banner.webp", {"quality": 100}),
        )

        for image_format, filename, save_options in cases:
            buffer = BytesIO()
            Image.effect_noise((800, 600), 100).convert("RGB").save(
                buffer, format=image_format, **save_options
            )
            upload = SimpleUploadedFile(filename, buffer.getvalue())

            result = optimize_uploaded_file(upload)

            self.assertTrue(result.optimized, result.skipped_reason)
            self.assertEqual(result.output_format, image_format)
            self.assertEqual(result.output_name, filename)

    @override_settings(IMAGE_OPTIMIZER={
        "ENABLED": True,
        "OUTPUT_FORMAT": "WEBP",
        "WEBP_QUALITY": 30,
        "MAX_UPLOAD_SIZE": 10_000_000,
        "MAX_IMAGE_PIXELS": 40_000_000,
        "MAX_WIDTH": 1920,
        "MAX_HEIGHT": 1920,
        "SKIP_ANIMATED": True,
        "KEEP_ORIGINAL": True,
    })
    def test_optimizer_returns_result(self):
        upload = make_image()
        result = optimize_uploaded_file(upload)
        self.assertEqual(result.original_size, upload.size)
        self.assertIn(result.skipped_reason, (None, "no_size_saving"))

    @override_settings(IMAGE_OPTIMIZER={
        "ENABLED": True,
        "OUTPUT_FORMAT": "WEBP",
        "MAX_UPLOAD_SIZE": 1,
        "MAX_IMAGE_PIXELS": 40_000_000,
        "MAX_WIDTH": 1920,
        "MAX_HEIGHT": 1920,
        "SKIP_ANIMATED": True,
        "KEEP_ORIGINAL": True,
    })
    def test_large_file_is_skipped(self):
        upload = make_image()
        result = optimize_uploaded_file(upload)
        self.assertFalse(result.optimized)
        self.assertEqual(result.skipped_reason, "max_upload_size")


class MiddlewareTests(SimpleTestCase):
    @override_settings(IMAGE_OPTIMIZER={
        "ENABLED": True,
        "OUTPUT_FORMAT": "WEBP",
        "WEBP_QUALITY": 82,
        "MAX_UPLOAD_SIZE": 20 * 1024 * 1024,
        "MAX_IMAGE_PIXELS": 40_000_000,
        "MAX_WIDTH": 1920,
        "MAX_HEIGHT": 1920,
        "SKIP_ANIMATED": True,
        "KEEP_ORIGINAL": True,
    })
    def test_optimizes_multipart_put_and_patch_files_for_drf(self):
        middleware = ImageCompressionMiddleware(lambda request: None)
        request_factory = RequestFactory()

        for method in ("PUT", "PATCH"):
            image_bytes = BytesIO()
            Image.effect_noise((1600, 1200), 100).convert("RGB").save(
                image_bytes, format="JPEG", quality=100, subsampling=0
            )
            original_size = image_bytes.tell()
            body = encode_multipart(
                BOUNDARY,
                {
                    "sub_img": SimpleUploadedFile(
                        "subject.jpg",
                        image_bytes.getvalue(),
                        content_type="image/jpeg",
                    )
                },
            )
            request = request_factory.generic(
                method, "/subject/", body, content_type=MULTIPART_CONTENT
            )

            middleware.process_view(request, None, (), {})

            optimized_file = Request(request, parsers=[MultiPartParser()]).data[
                "sub_img"
            ]
            self.assertLess(optimized_file.size, original_size)
            self.assertEqual(optimized_file.name, "subject.webp")
