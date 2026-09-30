from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from dateutil import parser as date_parser


@dataclass(slots=True)
class PageExtraction:
    title: str | None
    image_urls: list[str]
    dates: list[tuple[str, datetime, str]]


def _parse_date(value: object) -> datetime | None:
    if not isinstance(value, str) or len(value.strip()) < 6:
        return None
    try:
        dt = date_parser.parse(value.strip())
    except (ValueError, TypeError, OverflowError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _walk_json(
    value: object,
    images: set[str],
    dates: list[tuple[str, datetime, str]],
    base_url: str,
) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            lower = key.lower()
            if lower in {"image", "thumbnailurl", "contenturl"}:
                candidates = item if isinstance(item, list) else [item]
                for candidate in candidates:
                    if isinstance(candidate, str):
                        images.add(urljoin(base_url, candidate))
                    elif isinstance(candidate, dict) and isinstance(candidate.get("url"), str):
                        images.add(urljoin(base_url, candidate["url"]))
            if lower in {"datepublished", "datecreated", "uploaddate"}:
                dt = _parse_date(item)
                if dt:
                    dates.append(("page_claimed_date", dt, str(item)))
            _walk_json(item, images, dates, base_url)
    elif isinstance(value, list):
        for item in value:
            _walk_json(item, images, dates, base_url)


def extract_page(html: str, base_url: str) -> PageExtraction:
    soup = BeautifulSoup(html, "lxml")
    images: set[str] = set()
    dates: list[tuple[str, datetime, str]] = []

    for tag in soup.select("img[src], img[data-src], source[srcset], img[srcset]"):
        for attr in ("src", "data-src"):
            value = tag.get(attr)
            if value:
                images.add(urljoin(base_url, value.strip()))
        srcset = tag.get("srcset")
        if srcset:
            for item in srcset.split(","):
                url = item.strip().split(" ")[0]
                if url:
                    images.add(urljoin(base_url, url))

    for selector in (
        'meta[property="og:image"]',
        'meta[name="twitter:image"]',
        'meta[property="twitter:image"]',
    ):
        for tag in soup.select(selector):
            value = tag.get("content")
            if value:
                images.add(urljoin(base_url, value))

    for script in soup.select('script[type="application/ld+json"]'):
        try:
            _walk_json(json.loads(script.string or script.get_text()), images, dates, base_url)
        except (json.JSONDecodeError, TypeError):
            continue

    for selector in (
        'meta[property="article:published_time"]',
        'meta[name="date"]',
        'meta[name="datePublished"]',
        'meta[name="publishdate"]',
        'meta[name="pubdate"]',
    ):
        for tag in soup.select(selector):
            raw = tag.get("content")
            dt = _parse_date(raw)
            if dt and raw:
                dates.append(("page_claimed_date", dt, raw))
    for tag in soup.select("time[datetime]"):
        raw = tag.get("datetime")
        dt = _parse_date(raw)
        if dt and raw:
            dates.append(("page_claimed_date", dt, raw))

    for tag in soup.select('[style*="background-image"]'):
        match = re.search(
            r"""background-image\s*:\s*url\(['"]?([^'")]+)""",
            tag.get("style", ""),
            re.IGNORECASE,
        )
        if match:
            images.add(urljoin(base_url, match.group(1)))

    title = soup.title.get_text(strip=True) if soup.title else None
    clean = [url for url in images if url.startswith(("http://", "https://"))]
    return PageExtraction(title=title, image_urls=clean, dates=dates)
