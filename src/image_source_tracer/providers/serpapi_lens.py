from __future__ import annotations

import hashlib
from datetime import UTC
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from dateutil import parser as date_parser

from image_source_tracer.config import Settings
from image_source_tracer.providers.base import ProviderCandidate, ReverseImageProvider
from image_source_tracer.storage.cache import FileCache


class GoogleLensProvider(ReverseImageProvider):
    def __init__(self, settings: Settings):
        self.settings = settings
        self.cache = FileCache(settings.cache_dir / "providers")

    async def search(self, image_path: Path) -> list[ProviderCandidate]:
        if not self.settings.serpapi_api_key:
            raise RuntimeError("SERPAPI_API_KEY is not configured")
        digest = hashlib.sha256(image_path.read_bytes()).hexdigest()
        key = f"google_lens:{digest}"
        cached = self.cache.get_json(key)
        if cached is None:
            async with httpx.AsyncClient(
                timeout=self.settings.request_timeout_seconds, follow_redirects=True
            ) as client:
                with image_path.open("rb") as handle:
                    upload = await client.post(
                        "https://serpapi.com/image",
                        data={"api_key": self.settings.serpapi_api_key},
                        files={"image": (image_path.name, handle, "image/jpeg")},
                    )
                upload.raise_for_status()
                upload_json = upload.json()
                if upload_json.get("error"):
                    raise RuntimeError(
                        f"SerpAPI image upload failed: {upload_json['error']}"
                    )
                response = await client.get(
                    "https://serpapi.com/search",
                    params={
                        "engine": "google_lens",
                        "image_id": upload_json["image_id"],
                        "api_key": self.settings.serpapi_api_key,
                        "type": "visual_matches",
                    },
                )
                response.raise_for_status()
                cached = response.json()
                if cached.get("error"):
                    raise RuntimeError(f"SerpAPI Google Lens failed: {cached['error']}")
                self.cache.set_json(key, cached)
        return self._parse(cached)

    @staticmethod
    def _parse(payload: dict) -> list[ProviderCandidate]:
        rows = payload.get("visual_matches") or payload.get("exact_matches") or []
        output = []
        for rank, row in enumerate(rows, start=1):
            link = row.get("link") or row.get("source")
            if not isinstance(link, str) or not link.startswith(("http://", "https://")):
                continue
            provider_date = None
            raw_date = row.get("date")
            if raw_date:
                try:
                    provider_date = date_parser.parse(str(raw_date))
                    if provider_date.tzinfo is None:
                        provider_date = provider_date.replace(tzinfo=UTC)
                except (ValueError, TypeError):
                    pass
            output.append(
                ProviderCandidate(
                    provider="google_lens",
                    source_page_url=link,
                    image_url=row.get("image"),
                    thumbnail_url=row.get("thumbnail"),
                    title=row.get("title"),
                    domain=urlsplit(link).hostname,
                    provider_date=provider_date,
                    provider_rank=rank,
                    metadata={
                        key: row.get(key)
                        for key in ("source", "position", "type")
                        if row.get(key) is not None
                    },
                )
            )
        return output
