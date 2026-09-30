from __future__ import annotations

import asyncio
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from dateutil import parser as date_parser
from sqlalchemy import select

from image_source_tracer.archives.commoncrawl import CommonCrawlClient
from image_source_tracer.archives.wayback import WaybackClient
from image_source_tracer.config import Settings, get_settings
from image_source_tracer.crawler.client import Crawler
from image_source_tracer.crawler.extract import PageExtraction, extract_page
from image_source_tracer.crawler.urls import canonicalize_url
from image_source_tracer.evidence.service import reliability_for
from image_source_tracer.logging import log_event
from image_source_tracer.providers.serpapi_lens import GoogleLensProvider
from image_source_tracer.similarity.clip import ClipEmbedder
from image_source_tracer.similarity.hashes import hash_distance, save_normalized_and_search_copy
from image_source_tracer.storage.db import SessionLocal
from image_source_tracer.storage.models import (
    CandidateImage,
    CandidatePage,
    Evidence,
    InputImage,
    MatchResult,
    SearchTask,
)


class SearchPipeline:
    def __init__(
        self,
        settings: Settings | None = None,
        provider=None,
        crawler=None,
        clip=None,
        wayback=None,
        commoncrawl=None,
    ):
        self.settings = settings or get_settings()
        self.provider = provider or GoogleLensProvider(self.settings)
        self.crawler = crawler or Crawler(self.settings)
        self.clip = clip or ClipEmbedder(self.settings)
        self.wayback = wayback or WaybackClient(self.settings)
        self.commoncrawl = commoncrawl or CommonCrawlClient(self.settings)

    def create_task(self, data: bytes, filename: str, content_type: str) -> str:
        del filename
        task_id = str(uuid4())
        original = self.settings.data_dir / "uploads" / f"{task_id}.source"
        normalized = self.settings.data_dir / "uploads" / f"{task_id}.png"
        search = self.settings.data_dir / "uploads" / f"{task_id}.search.jpg"
        original.write_bytes(data)
        fp = save_normalized_and_search_copy(data, normalized, search)
        with SessionLocal() as db:
            db.add(SearchTask(id=task_id, status="queued"))
            db.add(
                InputImage(
                    task_id=task_id,
                    original_path=str(original),
                    normalized_path=str(normalized),
                    search_path=str(search),
                    mime=content_type or fp.mime,
                    width=fp.width,
                    height=fp.height,
                    sha256=fp.sha256,
                    phash=fp.phash,
                    dhash=fp.dhash,
                )
            )
            db.commit()
        return task_id

    async def run(self, task_id: str) -> None:
        started = asyncio.get_running_loop().time()
        with SessionLocal() as db:
            task = db.get(SearchTask, task_id)
            image = db.scalar(select(InputImage).where(InputImage.task_id == task_id))
            if not task or not image:
                return
            task.status = "running"
            db.commit()
            input_phash = image.phash
            input_dhash = image.dhash
            input_path = Path(image.normalized_path)
            search_path = Path(image.search_path)
        try:
            candidates = await self.provider.search(search_path)
            pages = self._normalize_candidates(candidates)
            with SessionLocal() as db:
                db.add_all([CandidatePage(task_id=task_id, **row) for row in pages])
                db.commit()
            await self._crawl_pages(task_id, input_phash, input_dhash, input_path)
            await self._query_archives(task_id)
            with SessionLocal() as db:
                task = db.get(SearchTask, task_id)
                task.status = "completed"
                task.finished_at = datetime.now(UTC)
                db.commit()
            log_event(
                "task_completed",
                task_id=task_id,
                elapsed=round(asyncio.get_running_loop().time() - started, 2),
            )
        except Exception as exc:  # noqa: BLE001 - top-level task boundary persists failure state
            with SessionLocal() as db:
                task = db.get(SearchTask, task_id)
                if task:
                    task.status = "failed"
                    task.error = str(exc)[:2000]
                    task.finished_at = datetime.now(UTC)
                    db.commit()
            log_event("task_failed", task_id=task_id, failure_reason=str(exc))
        finally:
            await self.crawler.close()

    def _normalize_candidates(self, candidates) -> list[dict]:
        seen: set[str] = set()
        domains: Counter[str] = Counter()
        output: list[dict] = []
        for candidate in candidates:
            canonical = canonicalize_url(candidate.source_page_url)
            if not canonical or canonical in seen:
                continue
            domain = (urlsplit(canonical).hostname or "").lower()
            if domains[domain] >= self.settings.max_pages_per_domain:
                continue
            seen.add(canonical)
            domains[domain] += 1
            output.append(
                {
                    "provider": candidate.provider,
                    "page_url": candidate.source_page_url,
                    "canonical_url": canonical,
                    "title": candidate.title,
                    "domain": domain,
                    "provider_rank": candidate.provider_rank,
                    "provider_date": candidate.provider_date,
                    "provider_metadata": {
                        **candidate.metadata,
                        "image_url": candidate.image_url,
                        "thumbnail_url": candidate.thumbnail_url,
                    },
                }
            )
            if len(output) >= self.settings.max_candidate_pages:
                break
        return output

    async def _crawl_pages(
        self,
        task_id: str,
        input_phash: str,
        input_dhash: str,
        input_path: Path,
    ) -> None:
        with SessionLocal() as db:
            page_ids = list(
                db.scalars(select(CandidatePage.id).where(CandidatePage.task_id == task_id))
            )
        semaphore = asyncio.Semaphore(self.settings.crawl_concurrency)

        async def worker(page_id: int):
            async with semaphore:
                try:
                    await self._crawl_one(page_id, input_phash, input_dhash, input_path)
                except Exception as exc:  # noqa: BLE001 - candidate failures are intentionally isolated
                    with SessionLocal() as db:
                        page = db.get(CandidatePage, page_id)
                        task = db.get(SearchTask, task_id)
                        if page:
                            page.crawl_status = "failed"
                            page.crawl_error = str(exc)[:1000]
                        if task:
                            task.failed_pages += 1
                        db.commit()
                    log_event(
                        "candidate_failed",
                        task_id=task_id,
                        page_id=page_id,
                        failure_reason=str(exc),
                    )

        await asyncio.gather(*(worker(page_id) for page_id in page_ids))

    async def _crawl_one(
        self,
        page_id: int,
        input_phash: str,
        input_dhash: str,
        input_path: Path,
    ) -> None:
        with SessionLocal() as db:
            page = db.get(CandidatePage, page_id)
            if not page:
                return
            url = page.canonical_url
        fetched = await self.crawler.fetch_page(url)
        with SessionLocal() as db:
            page = db.get(CandidatePage, page_id)
            if not page:
                return
            page.crawl_status = fetched.status
            provider_urls = [
                value
                for value in (
                    (page.provider_metadata or {}).get("image_url"),
                    (page.provider_metadata or {}).get("thumbnail_url"),
                )
                if isinstance(value, str) and value.startswith(("http://", "https://"))
            ]
            if fetched.status == "ok":
                extraction = extract_page(fetched.html, fetched.final_url)
                if not extraction.image_urls and self.settings.enable_playwright_fallback:
                    rendered = await self.crawler._playwright_fetch(url)
                    if rendered:
                        extraction = extract_page(rendered, fetched.final_url)
                extraction.image_urls = list(dict.fromkeys([*extraction.image_urls, *provider_urls]))
            else:
                extraction = PageExtraction(
                    title=page.title,
                    image_urls=provider_urls,
                    dates=[],
                )
            if extraction.title and not page.title:
                page.title = extraction.title
            for kind, dt, raw in extraction.dates:
                db.add(
                    Evidence(
                        page_id=page_id,
                        type=kind,
                        timestamp=dt,
                        source_url=page.canonical_url,
                        reliability=reliability_for(kind),
                        raw_value=raw,
                    )
                )
            if page.provider_date:
                db.add(
                    Evidence(
                        page_id=page_id,
                        type="provider_date",
                        timestamp=page.provider_date,
                        source_url=page.page_url,
                        reliability=reliability_for("provider_date"),
                    )
                )
            if fetched.last_modified:
                try:
                    dt = date_parser.parse(fetched.last_modified)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=UTC)
                    db.add(
                        Evidence(
                            page_id=page_id,
                            type="http_last_modified",
                            timestamp=dt,
                            source_url=page.canonical_url,
                            reliability="low",
                            raw_value=fetched.last_modified,
                        )
                    )
                except (ValueError, TypeError):
                    pass
            db.commit()

        downloaded = []
        seen_sha: set[str] = set()
        for image_url in extraction.image_urls[: self.settings.max_images_per_page]:
            result = await self.crawler.download_image(image_url)
            if not result:
                continue
            path, fp = result
            if fp.sha256 in seen_sha:
                continue
            seen_sha.add(fp.sha256)
            downloaded.append((image_url, path, fp))
        if not downloaded:
            return

        similarities = self.clip.similarities(input_path, [item[1] for item in downloaded])
        with SessionLocal() as db:
            for (image_url, path, fp), clip_score in zip(
                downloaded, similarities, strict=True
            ):
                phash_distance = int(hash_distance(input_phash, fp.phash))
                dhash_distance = int(hash_distance(input_dhash, fp.dhash))
                strict = (
                    phash_distance <= self.settings.phash_max_distance
                    and dhash_distance <= self.settings.dhash_max_distance
                )
                match_type = (
                    "STRICT"
                    if strict
                    else (
                        "SIMILAR"
                        if clip_score >= self.settings.clip_similarity_threshold
                        else "REJECTED"
                    )
                )
                item = CandidateImage(
                    page_id=page_id,
                    image_url=image_url,
                    local_path=str(path),
                    mime=fp.mime,
                    width=fp.width,
                    height=fp.height,
                    sha256=fp.sha256,
                    phash=fp.phash,
                    dhash=fp.dhash,
                )
                db.add(item)
                db.flush()
                db.add(
                    MatchResult(
                        image_id=item.id,
                        phash_distance=phash_distance,
                        dhash_distance=dhash_distance,
                        strict_match=strict,
                        clip_similarity=clip_score,
                        match_type=match_type,
                    )
                )
            db.commit()

    async def _query_archives(self, task_id: str, refresh_empty_cache: bool = False) -> None:
        with SessionLocal() as db:
            rows = db.execute(
                select(CandidateImage, MatchResult, CandidatePage)
                .join(MatchResult)
                .join(CandidatePage)
                .where(
                    CandidatePage.task_id == task_id,
                    MatchResult.match_type.in_(["STRICT", "SIMILAR"]),
                )
            ).all()
        strict = [row for row in rows if row[1].match_type == "STRICT"]
        similar = sorted(
            [row for row in rows if row[1].match_type == "SIMILAR"],
            key=lambda row: row[1].clip_similarity or 0,
            reverse=True,
        )[: self.settings.similar_archive_top_n]
        seen_targets: set[tuple[int, str]] = set()
        for image, _, page in [*strict, *similar]:
            for target_url, image_id in (
                (page.canonical_url, None),
                (image.image_url, image.id),
            ):
                key = (page.id, target_url)
                if key in seen_targets:
                    continue
                seen_targets.add(key)
                if self.settings.enable_wayback:
                    try:
                        hit = await self.wayback.earliest(
                            target_url,
                            refresh_empty=refresh_empty_cache,
                        )
                        if hit:
                            self._save_archive_evidence(
                                page.id, image_id, "wayback_first_seen", hit
                            )
                    except Exception as exc:  # noqa: BLE001 - archive provider is best-effort
                        log_event(
                            "archive_failed",
                            task_id=task_id,
                            provider="wayback",
                            url=target_url,
                            failure_reason=str(exc),
                        )
                if self.settings.enable_common_crawl:
                    try:
                        hit = await self.commoncrawl.earliest(
                            target_url,
                            refresh_empty=refresh_empty_cache,
                        )
                        if hit:
                            self._save_archive_evidence(
                                page.id, image_id, "commoncrawl_first_seen", hit
                            )
                    except Exception as exc:  # noqa: BLE001 - archive provider is best-effort
                        log_event(
                            "archive_failed",
                            task_id=task_id,
                            provider="commoncrawl",
                            url=target_url,
                            failure_reason=str(exc),
                        )

    async def retry_archives(self, task_id: str) -> None:
        try:
            await self._query_archives(task_id, refresh_empty_cache=True)
        finally:
            await self.crawler.close()

    @staticmethod
    def _save_archive_evidence(page_id, image_id, kind, hit) -> None:
        with SessionLocal() as db:
            exists = db.scalar(
                select(Evidence.id).where(
                    Evidence.page_id == page_id,
                    Evidence.image_id == image_id,
                    Evidence.type == kind,
                    Evidence.timestamp == hit.timestamp,
                    Evidence.source_url == (hit.archived_url or hit.original_url),
                )
            )
            if exists:
                return
            db.add(
                Evidence(
                    page_id=page_id,
                    image_id=image_id,
                    type=kind,
                    timestamp=hit.timestamp,
                    source_url=hit.archived_url or hit.original_url,
                    reliability="high",
                    raw_value=hit.timestamp.isoformat(),
                    metadata_json=hit.metadata,
                )
            )
            db.commit()
