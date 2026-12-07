"""Create and check private, metadata-free JPEGs for the field-photo collection."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image, ImageDraw, ImageOps

from .photo_manifest import PHOTO_ID

RAW_FORMATS = ("JPEG", "PNG", "WEBP")
MAX_PIXELS = 60_000_000


def mask_regions(photo: Image.Image, boxes: list[list[int]]) -> None:
    """Replace marked content. Coordinates are inclusive on the upright image."""
    drawing = ImageDraw.Draw(photo)
    for box in boxes:
        if len(box) != 4 or any(type(value) is not int for value in box):
            raise ValueError("Use reviewed integer pixel coordinates for a redaction.")
        left, top, right, bottom = box
        if not (0 <= left < right < photo.width and 0 <= top < bottom < photo.height):
            raise ValueError("A reviewed redaction is outside the source copy.")
        drawing.rectangle(box, fill="black")


def checked_jpeg(path: Path) -> str:
    """Verify the canonical clean format and return the bytes' SHA-256."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("A clean photo must be a regular file.")
    with path.open("rb") as image_file:
        with Image.open(image_file, formats=("JPEG",)) as photo:
            if photo.mode != "RGB" or photo.width * photo.height > MAX_PIXELS:
                raise ValueError("Use a supported RGB JPEG for the clean photo.")
            if (
                photo.getexif()
                or "comment" in photo.info
                or any(
                    tag != "APP0"
                    or not body.startswith(b"JFIF\x00")
                    or len(body) != 14
                    or body[-2:] != b"\x00\x00"
                    for tag, body in photo.applist
                )
            ):
                raise ValueError("The JPEG contains metadata or an embedded thumbnail.")
            photo.load()
        image_file.seek(-2, os.SEEK_END)
        if image_file.read(2) != b"\xff\xd9":
            raise ValueError("The JPEG has trailing content or an incomplete image.")
        image_file.seek(0)
        return hashlib.file_digest(image_file, "sha256").hexdigest()


def prepare_photo(original: Path, output: Path, boxes: list[list[int]]) -> str:
    if output.suffix != ".jpg" or not PHOTO_ID.fullmatch(output.stem):
        raise ValueError("Name the clean photo in the FMB-001.jpg format.")
    if output.exists() or output.is_symlink():
        raise FileExistsError("Choose a new clean copy. Existing photos are write-once.")
    with Image.open(original, formats=RAW_FORMATS) as source:
        if source.width * source.height > MAX_PIXELS or getattr(source, "n_frames", 1) != 1:
            raise ValueError("Use a supported still photo within the pixel limit.")
        upright = ImageOps.exif_transpose(source).convert("RGB")
    clean = Image.new("RGB", upright.size)
    clean.paste(upright)
    mask_regions(clean, boxes)

    # Verify the new image before publishing it, with an atomic no-overwrite link.
    with NamedTemporaryFile(suffix=".jpg", dir=output.parent) as staging:
        staging_path = Path(staging.name)
        clean.save(staging_path, quality=94, format="JPEG")
        digest = checked_jpeg(staging_path)
        os.link(staging_path, output)
    return digest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("clean", type=Path)
    parser.add_argument(
        "--redactions", type=Path, help="JSON array of reviewed upright pixel boxes"
    )
    args = parser.parse_args()
    try:
        boxes = json.loads(args.redactions.read_text()) if args.redactions is not None else []
        print(prepare_photo(args.original, args.clean, boxes))
    except (OSError, ValueError, TypeError, Image.DecompressionBombError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
