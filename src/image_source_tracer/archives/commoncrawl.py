from __future__ import annotations

import asyncio
from datetime import UTC, datetime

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

    def _query_sync(self, url: str) -> list[dict]:
        import cdx_toolkit

        fetcher = cdx_toolkit.CDXFetcher(source="cc", cc_sort="ascending")
        rows: list[dict] = []
        for obj in fetcher.iter(url, from_ts="2008", to="2999", limit=25):
            rows.append(dict(obj))
            break
        return rows

    async def earliest(self, url: str) -> ArchiveHit | None:
        cached = self.cache.get_json(url)
        if cached is not None:
            return parse_commoncrawl_rows(cached)
        async with self._lock:
            rows = None
            last_error = None
            for attempt in range(3):
                try:
                    rows = await asyncio.wait_for(
                        asyncio.to_thread(self._query_sync, url),
                        timeout=max(30, self.settings.request_timeout_seconds * 3),
                    )
                    break
                except (TimeoutError, OSError) as exc:
                    last_error = exc
                    if attempt < 2:
                        await asyncio.sleep(2**attempt)
            if rows is None:
                raise RuntimeError(f"Common Crawl query failed: {last_error}")
            await asyncio.sleep(self.settings.archive_request_interval_seconds)
        self.cache.set_json(url, rows)
        return parse_commoncrawl_rows(rows)
