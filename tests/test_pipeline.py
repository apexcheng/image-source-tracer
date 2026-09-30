from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from image_source_tracer.pipeline.service import SearchPipeline
from image_source_tracer.storage.models import Base, CandidatePage, SearchTask


@pytest.mark.asyncio
async def test_single_candidate_failure_does_not_cancel_sibling(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine, expire_on_commit=False)
    with test_session() as db:
        db.add(SearchTask(id="task-1", status="running"))
        db.add_all(
            [
                CandidatePage(
                    task_id="task-1",
                    provider="fixture",
                    page_url="https://a.test/",
                    canonical_url="https://a.test/",
                ),
                CandidatePage(
                    task_id="task-1",
                    provider="fixture",
                    page_url="https://b.test/",
                    canonical_url="https://b.test/",
                ),
            ]
        )
        db.commit()

    pipeline = object.__new__(SearchPipeline)
    pipeline.settings = SimpleNamespace(crawl_concurrency=2)
    calls = []

    async def fake_crawl_one(page_id, *_):
        calls.append(page_id)
        if len(calls) == 1:
            raise RuntimeError("fixture failure")

    pipeline._crawl_one = fake_crawl_one
    monkeypatch.setattr("image_source_tracer.pipeline.service.SessionLocal", test_session)

    await pipeline._crawl_pages("task-1", "0" * 16, "0" * 16, None)

    assert len(calls) == 2
    with test_session() as db:
        task = db.get(SearchTask, "task-1")
        pages = db.query(CandidatePage).order_by(CandidatePage.id).all()
        assert task.failed_pages == 1
        assert pages[0].crawl_status == "failed"
        assert pages[1].crawl_status == "pending"
