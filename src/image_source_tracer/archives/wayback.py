from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from image_source_tracer.config import Settings
from image_source_tracer.storage.cache import FileCache


@dataclass(slots=True)
class ArchiveHit:
    timestamp: datetime
    original_url: str
    archived_url: str | None
    status: str | None
    metadata: dict


def parse_wayback_rows(payload) -> ArchiveHit | None:
    if not isinstance(payload, list) or len(payload) < 2:
        return None
    headers = payload[0]
    rows = [
        dict(zip(headers, row))
        for row in payload[1:]
        if isinstance(row, list) and len(row) == len(headers)
    ]
    rows = [row for row in rows if str(row.get("statuscode")) == "200"] or rows
    if not rows:
        return None
    row = min(rows, key=lambda item: str(item.get("timestamp", "99999999999999")))
    raw = str(row.get("timestamp", ""))
    try:
        timestamp = datetime.strptime(raw[:14], "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        return None
    original = row.get("original") or ""
    archived = f"https://web.archive.org/web/{raw}/{original}"
    return ArchiveHit(timestamp, original, archived, row.get("statuscode"), row)


class WaybackClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.cache = FileCache(settings.cache_dir / "archives" / "wayback")
        self._lock = asyncio.Lock()
        self._last_request = 0.0
        self._service_unavailable: str | None = None

    @retry(
        retry=retry_if_exception_type(httpx.HTTPError),
        wait=wait_exponential(min=1, max=8),
        stop=stop_after_attempt(3),
        reraise=True,
    )
    async def _request(self, url: str):
        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.get(
                "https://web.archive.org/cdx/search/cdx",
                params={
                    "url": url,
                    "output": "json",
                    "filter": "statuscode:200",
                    "fl": "timestamp,original,statuscode,digest",
                    "from": "1996",
                    "to": "2999",
                    "collapse": "digest",
                    "limit": "1",
                },
            )
            if response.status_code == 429:
                raise httpx.HTTPStatusError(
                    "Wayback rate limited",
                    request=response.request,
                    response=response,
                )
            response.raise_for_status()
            return response.json()

    async def earliest(self, url: str) -> ArchiveHit | None:
        if self._service_unavailable:
            raise RuntimeError(self._service_unavailable)
        cached = self.cache.get_json(url)
        if cached is not None:
            return parse_wayback_rows(cached)
        async with self._lock:
            if self._service_unavailable:
                raise RuntimeError(self._service_unavailable)
            loop = asyncio.get_running_loop()
            wait = self.settings.archive_request_interval_seconds - (
                loop.time() - self._last_request
            )
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                payload = await self._request(url)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in {502, 503, 504}:
                    self._service_unavailable = (
                        f"Wayback service unavailable: HTTP {exc.response.status_code}"
                    )
                raise
            self._last_request = loop.time()
        self.cache.set_json(url, payload)
        return parse_wayback_rows(payload)
