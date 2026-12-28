from io import BytesIO

from django.utils.deprecation import MiddlewareMixin

from .conf import get_options
from .processor import optimize_uploaded_file


class ImageCompressionMiddleware(MiddlewareMixin):
    """Optimize supported files in multipart request.FILES before the view runs."""

    def process_view(self, request, view_func, view_args, view_kwargs):
        options = get_options()
        if not options["ENABLED"]:
            return None

        if request.method not in {"POST", "PUT", "PATCH"}:
            return None

        if not (request.content_type or "").startswith("multipart/"):
            return None

        if request.method in {"PUT", "PATCH"}:
            request._post, request._files = request.parse_file_upload(
                request.META, request
            )

        only_fields = set(options["ONLY_FIELDS"])
        excluded_fields = set(options["EXCLUDE_FIELDS"])

        for field_name, uploaded_files in request.FILES.lists():
            if only_fields and field_name not in only_fields:
                continue
            if field_name in excluded_fields:
                continue

            for uploaded_file in uploaded_files:
                result = optimize_uploaded_file(uploaded_file, options)
                if not result.optimized:
                    uploaded_file.seek(0)
                    continue

                # Expose original bytes for an explicit model backup, if configured.
                if result.original is not None:
                    uploaded_file.image_optimizer_original = result.original

                uploaded_file.file.close()
                uploaded_file.file = BytesIO(result.file.read())
                uploaded_file.size = result.optimized_size
                uploaded_file.name = result.output_name
                uploaded_file.content_type = {
                    "WEBP": "image/webp",
                    "JPEG": "image/jpeg",
                    "PNG": "image/png",
                }.get(result.output_format, uploaded_file.content_type)
                uploaded_file.seek(0)

        return None
