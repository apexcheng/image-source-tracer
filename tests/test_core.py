from datetime import UTC, datetime

import pytest

from image_source_tracer.archives.commoncrawl import parse_commoncrawl_rows
from image_source_tracer.archives.wayback import WaybackClient, parse_wayback_rows
from image_source_tracer.config import Settings
from image_source_tracer.crawler.extract import extract_page
from image_source_tracer.crawler.urls import canonicalize_url
from image_source_tracer.evidence.service import earliest_evidence


def test_url_canonicalization():
    assert (
        canonicalize_url("https://Example.COM/a?utm_source=x&b=2#frag")
        == "https://example.com/a?b=2"
    )


def test_html_image_and_date_extraction():
    html = """<html><head>
    <meta property="og:image" content="/hero.jpg">
    <meta property="article:published_time" content="2020-01-02T03:04:05Z">
    <script type="application/ld+json">
    {"@type":"Product","image":["/p1.jpg"],"dateCreated":"2019-01-01"}
    </script></head><body><img src="/x.jpg">
    <picture><source srcset="/a.webp 1x, /b.webp 2x"></picture>
    </body></html>"""
    result = extract_page(html, "https://example.com/product")
    assert "https://example.com/hero.jpg" in result.image_urls
    assert "https://example.com/p1.jpg" in result.image_urls
    assert len(result.dates) >= 2


def test_wayback_parser_prefers_earliest_200():
    payload = [
        ["timestamp", "original", "statuscode", "digest"],
        ["20200101000000", "https://x.test", "200", "a"],
        ["20180101000000", "https://x.test", "200", "b"],
    ]
    assert parse_wayback_rows(payload).timestamp.year == 2018


def test_commoncrawl_parser():
    hit = parse_commoncrawl_rows(
        [
            {
                "timestamp": "20170203040506",
                "url": "https://x.test",
                "status": "200",
                "filename": "x.warc.gz",
            }
        ]
    )
    assert hit.timestamp.year == 2017


def test_earliest_evidence():
    class E:
        def __init__(self, year):
            self.timestamp = datetime(year, 1, 1, tzinfo=UTC)

    assert earliest_evidence([E(2020), E(2017)]).timestamp.year == 2017


@pytest.mark.asyncio
async def test_wayback_retry_refreshes_empty_cache(tmp_path, monkeypatch):
    settings = Settings(cache_dir=tmp_path / "cache", data_dir=tmp_path / "data")
    client = WaybackClient(settings)
    url = "https://example.com/item"
    client.cache.set_json(url, [])
    calls = 0

    async def fake_request(request_url):
        nonlocal calls
        calls += 1
        assert request_url == url
        return [
            ["timestamp", "original", "statuscode", "digest"],
            ["20250427171817", url, "200", "digest"],
        ]

    monkeypatch.setattr(client, "_request", fake_request)

    assert await client.earliest(url) is None
    refreshed = await client.earliest(url, refresh_empty=True)
    assert calls == 1
    assert refreshed.timestamp == datetime(2025, 4, 27, 17, 18, 17, tzinfo=UTC)
