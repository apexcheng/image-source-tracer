from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile
from sqlalchemy import select

from image_source_tracer.evidence.service import earliest_evidence
from image_source_tracer.pipeline.service import SearchPipeline
from image_source_tracer.storage.db import SessionLocal
from image_source_tracer.storage.models import (
    CandidateImage,
    CandidatePage,
    Evidence,
    MatchResult,
    SearchTask,
)

router = APIRouter(prefix="/api")
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}


@router.post("/search")
async def create_search(
    background_tasks: BackgroundTasks,
    image: Annotated[UploadFile, File()],
):
    if image.content_type not in ALLOWED_TYPES:
        raise HTTPException(415, "Only JPG/JPEG, PNG and WebP are supported")
    data = await image.read()
    if not data:
        raise HTTPException(400, "Empty upload")
    pipeline = SearchPipeline()
    try:
        task_id = pipeline.create_task(
            data,
            image.filename or "upload",
            image.content_type or "application/octet-stream",
        )
    except Exception as exc:
        raise HTTPException(400, f"Invalid image: {exc}") from exc
    background_tasks.add_task(pipeline.run, task_id)
    return {"task_id": task_id}


@router.get("/search/{task_id}")
def search_status(task_id: str):
    with SessionLocal() as db:
        task = db.get(SearchTask, task_id)
        if not task:
            raise HTTPException(404, "Task not found")
        return {
            "task_id": task.id,
            "status": task.status,
            "error": task.error,
            "failed_pages": task.failed_pages,
            "created_at": task.created_at,
            "finished_at": task.finished_at,
        }


@router.post("/search/{task_id}/retry-archives")
async def retry_archives(task_id: str, background_tasks: BackgroundTasks):
    with SessionLocal() as db:
        task = db.get(SearchTask, task_id)
        if not task:
            raise HTTPException(404, "Task not found")
        has_matches = db.scalar(
            select(MatchResult.id)
            .join(CandidateImage)
            .join(CandidatePage)
            .where(
                CandidatePage.task_id == task_id,
                MatchResult.match_type.in_(["STRICT", "SIMILAR"]),
            )
            .limit(1)
        )
        if not has_matches:
            raise HTTPException(409, "Task has no STRICT or SIMILAR matches")
    pipeline = SearchPipeline()
    background_tasks.add_task(pipeline.retry_archives, task_id)
    return {"task_id": task_id, "status": "archive_retry_started"}


@router.get("/search/{task_id}/results")
def search_results(task_id: str):
    with SessionLocal() as db:
        task = db.get(SearchTask, task_id)
        if not task:
            raise HTTPException(404, "Task not found")
        rows = db.execute(
            select(CandidateImage, MatchResult, CandidatePage)
            .join(MatchResult)
            .join(CandidatePage)
            .where(
                CandidatePage.task_id == task_id,
                MatchResult.match_type.in_(["STRICT", "SIMILAR"]),
            )
        ).all()
        results = []
        for image, match, page in rows:
            evidence = list(
                db.scalars(
                    select(Evidence).where(
                        Evidence.page_id == page.id,
                        (Evidence.image_id == image.id) | (Evidence.image_id.is_(None)),
                    )
                )
            )
            first = earliest_evidence(evidence)
            results.append(
                {
                    "page_url": page.canonical_url,
                    "image_url": image.image_url,
                    "title": page.title,
                    "domain": page.domain,
                    "match_type": match.match_type,
                    "phash_distance": match.phash_distance,
                    "dhash_distance": match.dhash_distance,
                    "clip_similarity": match.clip_similarity,
                    "earliest_evidence_at": first.timestamp if first else None,
                    "earliest_evidence_type": first.type if first else None,
                    "evidence": [
                        {
                            "type": item.type,
                            "timestamp": item.timestamp,
                            "source_url": item.source_url,
                            "reliability": item.reliability,
                            "raw_value": item.raw_value,
                        }
                        for item in sorted(evidence, key=lambda item: item.timestamp)
                    ],
                }
            )

        def sort_key(item):
            timestamp = item["earliest_evidence_at"]
            if timestamp is not None and timestamp.tzinfo is not None:
                timestamp = timestamp.replace(tzinfo=None)
            return (
                0 if item["match_type"] == "STRICT" else 1,
                timestamp is None,
                timestamp.isoformat() if timestamp else "9999-12-31T23:59:59.999999",
            )

        results.sort(key=sort_key)
        for rank, item in enumerate(results, start=1):
            item["rank"] = rank
        return {"task_id": task_id, "status": task.status, "results": results}
