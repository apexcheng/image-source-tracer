import io

from PIL import Image

from image_source_tracer.similarity.hashes import (
    fingerprint_bytes,
    hash_distance,
    save_normalized_and_search_copy,
)


def make_image(size=(800, 600), color=(80, 180, 220)):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="PNG")
    return out.getvalue()


def test_upload_normalization_and_compression(tmp_path):
    data = make_image((2200, 1600))
    original = tmp_path / "original.png"
    search = tmp_path / "search.jpg"
    fp = save_normalized_and_search_copy(data, original, search, max_bytes=50_000)
    assert original.exists() and search.exists()
    assert search.stat().st_size <= 50_000
    assert fp.width == 2200


def test_hash_same_image():
    data = make_image()
    left = fingerprint_bytes(data)
    right = fingerprint_bytes(data)
    assert hash_distance(left.phash, right.phash) == 0
    assert hash_distance(left.dhash, right.dhash) == 0
