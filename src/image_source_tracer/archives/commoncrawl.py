from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

import httpx

from image_source_tracer.archives.wayback import ArchiveHit
from image_source_tracer.config import Settings
from image_source_tracer.storage.cache import FileCache


def parse_commoncrawl_rows(rows: list[dict]) -> ArchiveHit | None:
    valid = [
        row
        for row in rows
        if str(row.get("status")) in {"200", "-"} and row.get("timestamp")
    ]
    if not valid:
        return None
    row = min(valid, key=lambda item: str(item["timestamp"]))
    raw = str(row["timestamp"])
    try:
        timestamp = datetime.strptime(raw[:14], "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        return None
    return ArchiveHit(
        timestamp,
        row.get("url") or "",
        None,
        row.get("status"),
        row,
    )


class CommonCrawlClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.cache = FileCache(settings.cache_dir / "archives" / "commoncrawl")
        self._lock = asyncio.Lock()
        self._history_unavailable: str | None = None

    @staticmethod
    def _index_urls() -> list[str]:
        import cdx_toolkit

        fetcher = cdx_toolkit.CDXFetcher(source="cc", cc_sort="ascending")
        return list(fetcher.raw_index_list)

    async def _query_index(
        self,
        client: httpx.AsyncClient,
        index_url: str,
        url: str,
    ) -> list[dict]:
        last_error = None
        for attempt in range(3):
            try:
                response = await client.get(
                    index_url,
                    params={
                        "url": url,
                        "output": "json",
                        "filter": "status:200",
                        "matchType": "exact",
                    },
                )
                response.raise_for_status()
                rows = []
                for line in response.text.splitlines():
                    if line.strip():
                        rows.append(json.loads(line))
                return rows
            except (httpx.HTTPError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt < 2:
                    await asyncio.sleep(2**attempt)
        raise RuntimeError(f"Common Crawl index query failed: {index_url}: {last_error}")

    async def _query_all_indexes(self, url: str) -> list[dict]:
        indexes = self._index_urls()
        batch_size = max(1, self.settings.common_crawl_batch_size)
        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            for start in range(0, len(indexes), batch_size):
                batch = indexes[start : start + batch_size]
                results = await asyncio.gather(
                    *(self._query_index(client, index_url, url) for index_url in batch)
                )
                hits = [row for rows in results for row in rows]
                if hits:
                    return hits
                if start + batch_size < len(indexes):
                    await asyncio.sleep(self.settings.archive_request_interval_seconds)
        return []

    async def earliest(self, url: str, refresh_empty: bool = False) -> ArchiveHit | None:
        if self._history_unavailable:
            raise RuntimeError(self._history_unavailable)
        cached = self.cache.get_json(url)
        if cached is not None and (cached or not refresh_empty):
            return parse_commoncrawl_rows(cached)
        async with self._lock:
            if self._history_unavailable:
                raise RuntimeError(self._history_unavailable)
            try:
                rows = await self._query_all_indexes(url)
            except RuntimeError as exc:
                self._history_unavailable = str(exc)
                raise
        self.cache.set_json(url, rows)
        return parse_commoncrawl_rows(rows)
