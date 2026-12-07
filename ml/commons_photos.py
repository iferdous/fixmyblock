"""Collect bounded Wikimedia Commons photo candidates for private visual review."""

import argparse
import csv
import hashlib
import html
import re
import time
from collections import Counter
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError

from .public_manifest import LICENCE_PATHS, PUBLIC_FIELDS

API = "https://commons.wikimedia.org/w/api.php"
AGENT = "FixMyBlock/0.1 (https://github.com/iferdous/FixMyBlock-311; public photo evaluation)"
MAX_BYTES = 25_000_000
MAX_PIXELS = 60_000_000
MEDIA_HOSTS = {"upload.wikimedia.org", "thumb.wikimedia.org"}
LICENCES = {path.rstrip("/"): key for key, path in LICENCE_PATHS.items()}
DISCOVERY = {
    "pothole": ("Potholes",),
    "abandoned_vehicle": ("Abandoned automobiles", "Abandoned vehicles"),
    "graffiti": (
        "Graffiti in Philadelphia",
        "Graffiti on street furniture",
        "Tagging",
        "Graffiti on walls",
    ),
    "illegal_dumping": ("Illegal dumping", "Fly-tipping in the United Kingdom"),
    "streetlight": ("Damaged street lights", "Damaged street lights in Czechia"),
    "sidewalk": (
        "Damaged sidewalks",
        "Damaged sidewalks in the United States",
        "Damaged sidewalks in Brazil",
        "Plant roots damage in pavements",
    ),
    "unsupported": ("Cars parked on streets", "Street lights in Philadelphia"),
}
TITLE_HINTS = {
    "pothole": ("pothole",),
    "abandoned_vehicle": ("abandon", "derelict", "discarded", "left"),
    "graffiti": ("tag", "vandal", "graffiti"),
    "illegal_dumping": ("fly tip", "dumping", "flytip", "dumped", "fly-tip"),
    "streetlight": ("broken", "damaged", "fallen", "lampa", "lamp", "lucerna"),
    "sidewalk": ("sidewalk", "pavement", "paving", "acera", "walkway"),
    "unsupported": ("parked", "streetlight", "street light"),
}
SECONDARY_DISCOVERY = {
    "pothole": ("Potholes in the United States", "Potholes in the United Kingdom"),
    "abandoned_vehicle": (
        "Abandoned automobiles in the United States",
        "Abandoned automobiles in the United Kingdom",
        "Abandoned automobiles in France",
    ),
    "graffiti": (
        "Graffiti on street furniture",
        "Graffiti on buildings",
        "Tagging",
        "Graffiti on doors",
    ),
    "illegal_dumping": ("Fly-tipping in the United Kingdom", "Illegal dumping"),
    "streetlight": ("Damaged street lights", "Damaged street lights in Czechia"),
    "sidewalk": (
        "Damaged sidewalks in the United States",
        "Damaged sidewalks in Brazil",
        "Plant roots damage in pavements",
    ),
    "unsupported": ("Speed bumps", "Roadworks in the United States", "Street lights at night"),
}
SECONDARY_SEARCH = {
    "abandoned_vehicle": ('"abandoned car" street', '"abandoned vehicle" roadside'),
    "graffiti": (
        'graffiti tag "utility box"',
        "graffiti tag sidewalk",
        '"graffiti" vandalised cabinet',
        '"graffiti" utility vandalism',
        '"tag" graffiti street sign',
    ),
    "illegal_dumping": ('"fly tipping" roadside', '"illegal dumping" street waste'),
    "streetlight": (
        '"damaged street lamp"',
        '"broken street light"',
        '"fallen street light"',
        '"street light" outage',
        '"broken lamppost"',
        '"broken lantern" street',
    ),
    "sidewalk": (
        '"damaged sidewalk" tree',
        '"broken sidewalk" curb',
        '"uneven pavement" footpath',
        '"sidewalk" "tree roots" damage',
        '"broken paving" footpath',
        '"raised sidewalk" slab',
    ),
    "unsupported": ('"parked cars" street', '"street lights" night'),
}


class Commons:
    def __init__(self, client: httpx.Client):
        self.client = client

    def query(self, **params) -> dict:
        response = self.client.get(
            API,
            params={"action": "query", "format": "json", "formatversion": "2", **params},
        )
        response.raise_for_status()
        data = response.json()
        if "error" in data:
            raise ValueError("Wikimedia rejected the metadata query.")
        time.sleep(0.3)
        return data

    def category(self, name: str) -> list[int]:
        data = self.query(
            list="categorymembers",
            cmtitle=f"Category:{name}",
            cmtype="file",
            cmlimit=160,
        )
        return [member["pageid"] for member in data["query"]["categorymembers"]]

    def search(self, query: str) -> list[int]:
        data = self.query(list="search", srnamespace=6, srlimit=32, srsearch=query)
        return [member["pageid"] for member in data["query"]["search"]]

    def metadata(self, ids: list[int]) -> list[dict]:
        pages = []
        for start in range(0, len(ids), 35):
            data = self.query(
                prop="imageinfo",
                pageids="|".join(map(str, ids[start : start + 35])),
                iiprop="url|size|mime|sha1|extmetadata",
                iiurlwidth=960,
                iiextmetadatafilter=(
                    "LicenseUrl|Artist|Credit|ImageDescription|Restrictions|AttributionRequired"
                ),
            )
            pages.extend(data["query"]["pages"])
        return pages

    def photo(self, url: str, destination: Path) -> str:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc not in MEDIA_HOSTS:
            raise ValueError("Unexpected Wikimedia media host.")
        content = self._download(url)
        with Image.open(BytesIO(content)) as source:
            if source.width * source.height > MAX_PIXELS or getattr(source, "n_frames", 1) != 1:
                raise ValueError("Image exceeds the pixel limit or is animated.")
            photo = ImageOps.exif_transpose(source).convert("RGB")
            photo.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
            photo.save(destination, format="JPEG", quality=92)
        return hashlib.sha256(destination.read_bytes()).hexdigest()

    def _download(self, url: str) -> bytearray:
        for attempt in range(3):
            time.sleep(1.25)
            content = bytearray()
            with self.client.stream("GET", url) as response:
                if (response.status_code == 429 or response.status_code >= 500) and attempt < 2:
                    advised = response.headers.get("Retry-After", "")
                    delay = max(4 * (attempt + 1), int(advised) if advised.isdecimal() else 0)
                    if delay <= 60:
                        time.sleep(delay)
                        continue
                response.raise_for_status()
                for block in response.iter_bytes(65_536):
                    if len(content) + len(block) > MAX_BYTES:
                        raise ValueError("Image exceeds the download limit.")
                    content.extend(block)
                return content
        raise RuntimeError("Wikimedia media retry window was exhausted.")


def _text(value: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def candidate(page: dict, category: str) -> dict | None:
    if not page.get("imageinfo"):
        return None
    info = page["imageinfo"][0]
    attrs = info.get("extmetadata", {})

    def value(field):
        return attrs.get(field, {}).get("value", "")

    licence = urlsplit(value("LicenseUrl").strip())
    licence_id = LICENCES.get(licence.path.rstrip("/"))
    author = _text(value("Artist"))
    title = page["title"].removeprefix("File:")
    if (
        licence.hostname != "creativecommons.org"
        or not licence_id
        or not author
        or _text(value("Restrictions"))
        or info["mime"] not in {"image/jpeg", "image/png", "image/webp"}
        or info["size"] > MAX_BYTES
        or info["width"] * info["height"] > MAX_PIXELS
        or min(info["width"], info["height"]) < 280
    ):
        return None
    return {
        "category": category,
        "source_collection": "wikimedia_commons",
        "source_page": info["descriptionurl"],
        "source_asset_id": str(page["pageid"]),
        "source_author": author,
        "licence_id": licence_id,
        "licence_url": f"https://creativecommons.org{LICENCE_PATHS[licence_id]}",
        "title": title,
        "description": _text(value("ImageDescription"))[:1000],
        "original_sha1": info["sha1"],
        "media_url": info.get("thumburl", info["url"]),
        "original_url": info["url"],
    }


def _priority(row: dict) -> tuple:
    title = row["title"].casefold()
    features = sum(word in title for word in TITLE_HINTS[row["category"]])
    held = any(
        word in title
        for word in (
            "wikimedia",
            "junkyard",
            "scrapyard",
            "mural",
            "flag",
            "diagram",
            "sign warning",
        )
    )
    return held, -features, int(row["source_asset_id"])


def _sheet(rows: list[dict], directory: Path, category: str) -> None:
    cols, width, height, per_page = 4, 232, 193, 16
    out = directory / "sheets"
    out.mkdir(exist_ok=True)
    for start in range(0, len(rows), per_page):
        chunk = rows[start : start + per_page]
        sheet = Image.new(
            "RGB", (width * cols, height * ((len(chunk) + cols - 1) // cols)), "white"
        )
        labels = ImageDraw.Draw(sheet)
        for offset, row in enumerate(chunk):
            x, y = offset % cols * width, offset // cols * height
            with Image.open(directory / "images" / row["filename"]) as photo:
                preview = ImageOps.contain(photo, (width - 12, height - 23))
                sheet.paste(preview, (x + (width - preview.width) // 2, y + 2))
            labels.text((x + 6, y + height - 18), row["photo_id"], fill="black")
        sheet.save(out / f"{category}-{start // per_page + 1}.jpg", quality=88)


def _write_csv(path: Path, rows: list[dict], fields: tuple[str, ...]) -> None:
    with path.open("w", encoding="utf-8", newline="") as dest:
        writer = csv.DictWriter(dest, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def collect(
    source: Commons,
    output: Path,
    limit: int,
    offset: int,
    categories: set[str],
    batch: int,
    *,
    secondary: bool = False,
    exclude: frozenset[str] = frozenset(),
) -> dict:
    images = output / "images"
    images.mkdir(parents=True)
    all_rows = []
    hashes = set()
    chosen = set(exclude)
    counts = {}
    discovery = SECONDARY_DISCOVERY if secondary else DISCOVERY
    for index, (category, sources) in enumerate(discovery.items(), 1):
        if category not in categories:
            continue
        file_ids = [page_id for name in sources for page_id in source.category(name)]
        queries = SECONDARY_SEARCH.get(category, ()) if secondary else ()
        file_ids.extend(page_id for query in queries for page_id in source.search(query))
        ids = [page_id for page_id in dict.fromkeys(file_ids) if str(page_id) not in chosen]
        priority = (
            (lambda row: (*_priority(row)[:2], -int(row["source_asset_id"])))
            if secondary
            else _priority
        )
        choices = sorted(
            filter(None, (candidate(page, category) for page in source.metadata(ids))),
            key=priority,
        )
        authors = Counter()
        failures = Counter()
        selected = []
        for found in choices[offset:]:
            if len(selected) == limit:
                break
            asset_id = found["source_asset_id"]
            if asset_id in chosen or authors[found["source_author"]] >= 4:
                continue
            photo_id = f"PUB-{batch * 10000 + index * 1000 + offset + len(selected) + 1}"
            filename = f"{photo_id}.jpg"
            destination = images / filename
            try:
                digest = source.photo(found["media_url"], destination)
            except httpx.HTTPError as error:
                code = (
                    error.response.status_code
                    if isinstance(error, httpx.HTTPStatusError)
                    else "transport"
                )
                failures[code] += 1
                destination.unlink(missing_ok=True)
                if failures[code] >= 4:
                    break
                continue
            except (UnidentifiedImageError, ValueError, OSError):
                failures["invalid_image"] += 1
                destination.unlink(missing_ok=True)
                continue
            if digest in hashes:
                destination.unlink()
                continue
            hashes.add(digest)
            chosen.add(asset_id)
            authors[found["source_author"]] += 1
            selected.append(
                found
                | {
                    "photo_id": photo_id,
                    "filename": filename,
                    "review_status": "candidate",
                    "pool": "challenge" if category == "unsupported" else "baseline",
                    "licence_checked_at": datetime.now(UTC).date().isoformat(),
                    "sha256": digest,
                }
            )
        _sheet(selected, output, category)
        counts[category] = len(selected)
        print(
            f"{category}: {len(selected)} candidates from {len(choices)} eligible records. "
            f"Media failures {dict(failures)}.",
            flush=True,
        )
        all_rows.extend(selected)
    _write_csv(output / "candidates.csv", all_rows, PUBLIC_FIELDS)
    _write_csv(
        output / "source-details.csv",
        all_rows,
        ("photo_id", "title", "description", "original_sha1", "media_url", "original_url"),
    )
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--limit", type=int, choices=range(1, 41), default=24, metavar="1–40")
    parser.add_argument("--offset", type=int, choices=range(100), default=0, metavar="0–99")
    parser.add_argument("--categories", default=",".join(DISCOVERY), help="Comma-separated IDs")
    parser.add_argument("--batch", type=int, choices=range(100), default=0, metavar="0–99")
    parser.add_argument("--secondary", action="store_true")
    parser.add_argument("--exclude-assets", type=Path, help="File of held-out Commons page IDs")
    args = parser.parse_args()
    categories = set(args.categories.split(","))
    if categories - DISCOVERY.keys():
        parser.error("Use known photo category IDs.")
    exclude = (
        frozenset(args.exclude_assets.read_text().split()) if args.exclude_assets else frozenset()
    )
    transport = httpx.HTTPTransport(retries=2)
    with httpx.Client(headers={"User-Agent": AGENT}, timeout=35, transport=transport) as client:
        counts = collect(
            Commons(client),
            args.output,
            args.limit,
            args.offset,
            categories,
            args.batch,
            secondary=args.secondary,
            exclude=exclude,
        )
    if not sum(counts.values()):
        parser.exit(1, "No images were available for review.\n")


if __name__ == "__main__":
    main()
