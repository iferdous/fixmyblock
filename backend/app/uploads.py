"""Bound and sanitize classification uploads in memory."""

from contextlib import asynccontextmanager
from typing import Annotated, BinaryIO

from fastapi import Request
from PIL import Image, ImageOps
from pydantic import BaseModel, Field, ValidationError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from .config import UPLOAD_OVERHEAD
from .errors import ApiError

MAX_DIMENSION = 4000
MAX_CLEAN_DIMENSION = 1024
IMAGE_TYPES = {
    "image/jpeg": ("JPEG", b"\xff\xd8\xff"),
    "image/png": ("PNG", b"\x89PNG\r\n\x1a\n"),
}
Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]


class Location(BaseModel):
    lat: Latitude | None = None
    lon: Longitude | None = None


def too_large() -> ApiError:
    return ApiError(413, "PAYLOAD_TOO_LARGE", "The photo exceeds the upload size limit.")


async def bounded_body(request: Request, limit: int):
    length = request.headers.get("content-length")
    if length is not None:
        try:
            length = int(length)
        except ValueError:
            raise ApiError(400, "INVALID_REQUEST", "Invalid request size.") from None
        if length > limit:
            raise too_large()

    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > limit:
            raise too_large()
        yield chunk


@asynccontextmanager
async def read_upload(request: Request, max_bytes: int):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != (
        "multipart/form-data"
    ):
        raise ApiError(415, "UNSUPPORTED_MEDIA_TYPE", "Use multipart/form-data to upload a photo.")

    body_limit = max_bytes + UPLOAD_OVERHEAD
    parser = MultiPartParser(
        request.headers,
        bounded_body(request, body_limit),
        max_files=1,
        max_fields=2,
        max_part_size=128,
    )
    # The stream cap bounds the parser's in-memory spool, including raw EXIF.
    parser.spool_max_size = body_limit
    try:
        form = await parser.parse()
    except MultiPartException:
        raise ApiError(
            400, "INVALID_MULTIPART", "Send one photo and optional coordinates."
        ) from None

    try:
        fields = dict(form)
        if set(fields) - {"photo", "lat", "lon"} or len(fields) != len(form.multi_items()):
            raise ApiError(422, "INVALID_REQUEST", "Send one photo and optional coordinates.")
        photo = fields.get("photo")
        if not isinstance(photo, UploadFile):
            raise ApiError(422, "MISSING_PHOTO", "A photo file is required.")
        if photo.content_type not in IMAGE_TYPES:
            raise ApiError(415, "UNSUPPORTED_MEDIA_TYPE", "Photo must be JPEG or PNG.")
        if photo.size > max_bytes:
            raise too_large()
        try:
            Location.model_validate({key: fields[key] for key in ("lat", "lon") if key in fields})
        except ValidationError:
            raise ApiError(
                422, "INVALID_LOCATION", "Latitude or longitude is out of range."
            ) from None
        yield photo
    finally:
        await form.close()


def clean_image(source: BinaryIO, content_type: str) -> Image.Image:
    image_format, signature = IMAGE_TYPES[content_type]
    if source.read(len(signature)) != signature:
        raise ApiError(415, "UNSUPPORTED_MEDIA_TYPE", "Photo contents must match JPEG or PNG.")
    source.seek(0)
    try:
        with Image.open(source, formats=(image_format,)) as original:
            if max(original.size) > MAX_DIMENSION:
                raise ApiError(
                    413, "IMAGE_TOO_LARGE", "Photo dimensions must be at most 4000×4000."
                )
            if getattr(original, "n_frames", 1) != 1:
                raise ApiError(422, "INVALID_IMAGE", "Send a single still image.")
            pixels = ImageOps.exif_transpose(original).convert("RGB")
            pixels.thumbnail((MAX_CLEAN_DIMENSION, MAX_CLEAN_DIMENSION), Image.Resampling.LANCZOS)
            # A new pixel-only image omits EXIF, ICC, PNG text, and embedded thumbnails.
            image = Image.new("RGB", pixels.size)
            image.paste(pixels)
            return image
    except Image.DecompressionBombError:
        raise ApiError(
            413, "IMAGE_TOO_LARGE", "Photo dimensions must be at most 4000×4000."
        ) from None
    except (OSError, ValueError, SyntaxError):
        raise ApiError(422, "INVALID_IMAGE", "The file could not be decoded as a photo.") from None
