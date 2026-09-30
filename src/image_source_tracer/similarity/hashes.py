import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

import imagehash
from PIL import Image, ImageOps


@dataclass(slots=True)
class ImageFingerprint:
    sha256: str
    phash: str
    dhash: str
    width: int
    height: int
    mime: str


def normalized_image(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image = ImageOps.exif_transpose(image)
    return image.convert("RGB")


def fingerprint_bytes(data: bytes) -> ImageFingerprint:
    raw = Image.open(io.BytesIO(data))
    mime = Image.MIME.get(raw.format, "application/octet-stream")
    image = ImageOps.exif_transpose(raw).convert("RGB")
    return ImageFingerprint(
        sha256=hashlib.sha256(data).hexdigest(),
        phash=str(imagehash.phash(image)),
        dhash=str(imagehash.dhash(image)),
        width=image.width,
        height=image.height,
        mime=mime,
    )


def hash_distance(left: str, right: str) -> int:
    return imagehash.hex_to_hash(left) - imagehash.hex_to_hash(right)


def save_normalized_and_search_copy(
    data: bytes,
    original_path: Path,
    search_path: Path,
    max_bytes: int = 500_000,
) -> ImageFingerprint:
    image = normalized_image(data)
    original_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(original_path, format="PNG", optimize=True)
    normalized_bytes = original_path.read_bytes()
    fp = ImageFingerprint(
        sha256=hashlib.sha256(normalized_bytes).hexdigest(),
        phash=str(imagehash.phash(image)),
        dhash=str(imagehash.dhash(image)),
        width=image.width,
        height=image.height,
        mime="image/png",
    )
    work = image.copy()
    quality = 90
    while True:
        out = io.BytesIO()
        work.save(out, format="JPEG", quality=quality, optimize=True)
        payload = out.getvalue()
        if len(payload) <= max_bytes:
            search_path.write_bytes(payload)
            return fp
        if quality > 55:
            quality -= 10
            continue
        new_size = (
            max(320, int(work.width * 0.82)),
            max(320, int(work.height * 0.82)),
        )
        if new_size == work.size:
            raise ValueError("unable to compress search image under upload limit")
        work = work.resize(new_size, Image.Resampling.LANCZOS)
        quality = 85
