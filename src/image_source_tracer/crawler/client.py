from __future__ import annotations

from dataclasses import asdict, dataclass

import httpx
from PIL import Image

from image_source_tracer.config import Settings
from image_source_tracer.similarity.hashes import fingerprint_bytes
from image_source_tracer.storage.cache import FileCache

BLOCKED_MARKERS = ("captcha", "verify you are human", "access denied", "sign in to continue")


@dataclass(slots=True)
class FetchedPage:
    html: str
    final_url: str
    last_modified: str | None
    status: str


class Crawler:
    def __init__(self, settings: Settings):
        self.settings = settings
        proxy = settings.https_proxy or settings.http_proxy or None
        self.client = httpx.AsyncClient(
            timeout=settings.request_timeout_seconds,
            follow_redirects=True,
            proxy=proxy,
            headers={"User-Agent": "Mozilla/5.0 ImageSourceTracer/0.1"},
        )
        self.html_cache = FileCache(settings.cache_dir / "html")
        self.image_url_cache = FileCache(settings.cache_dir / "images" / "urls")

    async def close(self) -> None:
        await self.client.aclose()

    async def fetch_page(self, url: str) -> FetchedPage:
        cached = self.html_cache.get_json(url)
        if cached:
            return FetchedPage(**cached)
        response = await self.client.get(url)
        ctype = response.headers.get("content-type", "")
        text = response.text if "text" in ctype or "html" in ctype else ""
        lower = text[:10000].lower()
        if response.status_code in {401, 403, 429} or any(
            marker in lower for marker in BLOCKED_MARKERS
        ):
            result = FetchedPage(
                "", str(response.url), response.headers.get("last-modified"), "blocked"
            )
        elif response.is_error:
            result = FetchedPage(
                "",
                str(response.url),
                response.headers.get("last-modified"),
                f"http_{response.status_code}",
            )
        else:
            if len(text.strip()) < 500 and self.settings.enable_playwright_fallback:
                rendered = await self._playwright_fetch(url)
                if rendered:
                    text = rendered
            result = FetchedPage(
                text, str(response.url), response.headers.get("last-modified"), "ok"
            )
        self.html_cache.set_json(url, asdict(result))
        return result

    async def _playwright_fetch(self, url: str) -> str | None:
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            return None
        try:
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(headless=True)
                page = await browser.new_page()
                await page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=int(self.settings.request_timeout_seconds * 1000),
                )
                html = await page.content()
                await browser.close()
                return html
        except Exception:  # noqa: BLE001 - optional browser fallback must never break crawling
            return None

    async def download_image(self, url: str):
        lowered_url = url.lower()
        if any(
            marker in lowered_url
            for marker in ("favicon", "/logo", "sprite", "avatar", "tracking", "pixel", "spacer")
        ):
            return None
        cached = self.image_url_cache.get_json(url)
        data = b""
        if cached:
            target = self.settings.cache_dir / "images" / cached["sha256"]
            if target.exists():
                data = target.read_bytes()
        if not data:
            try:
                response = await self.client.get(url)
                response.raise_for_status()
            except httpx.HTTPError:
                return None
            if not response.headers.get("content-type", "").lower().startswith("image/"):
                return None
            data = response.content
            if len(data) < 1024:
                return None
        try:
            fp = fingerprint_bytes(data)
            if fp.width < self.settings.min_image_width or fp.height < self.settings.min_image_height:
                return None
            target = self.settings.cache_dir / "images" / fp.sha256
            if not target.exists():
                target.write_bytes(data)
            self.image_url_cache.set_json(url, {"sha256": fp.sha256})
            return target, fp
        except (OSError, ValueError, Image.DecompressionBombError):
            return None
