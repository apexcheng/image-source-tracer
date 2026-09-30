from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class SearchTask(Base):
    __tablename__ = "search_tasks"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    failed_pages: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    input_image: Mapped[InputImage | None] = relationship(back_populates="task", uselist=False)
    pages: Mapped[list[CandidatePage]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )


class InputImage(Base):
    __tablename__ = "input_images"
    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("search_tasks.id"), unique=True, index=True)
    original_path: Mapped[str] = mapped_column(Text)
    normalized_path: Mapped[str] = mapped_column(Text)
    search_path: Mapped[str] = mapped_column(Text)
    mime: Mapped[str] = mapped_column(String(64))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    phash: Mapped[str] = mapped_column(String(32))
    dhash: Mapped[str] = mapped_column(String(32))
    task: Mapped[SearchTask] = relationship(back_populates="input_image")


class CandidatePage(Base):
    __tablename__ = "candidate_pages"
    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("search_tasks.id"), index=True)
    provider: Mapped[str] = mapped_column(String(32), default="google_lens")
    page_url: Mapped[str] = mapped_column(Text)
    canonical_url: Mapped[str] = mapped_column(Text, index=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    provider_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provider_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    provider_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    crawl_status: Mapped[str] = mapped_column(String(32), default="pending")
    crawl_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    images: Mapped[list[CandidateImage]] = relationship(
        back_populates="page", cascade="all, delete-orphan"
    )
    evidences: Mapped[list[Evidence]] = relationship(
        back_populates="page", cascade="all, delete-orphan"
    )
    task: Mapped[SearchTask] = relationship(back_populates="pages")


class CandidateImage(Base):
    __tablename__ = "candidate_images"
    id: Mapped[int] = mapped_column(primary_key=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("candidate_pages.id"), index=True)
    image_url: Mapped[str] = mapped_column(Text)
    local_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    mime: Mapped[str | None] = mapped_column(String(64), nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    phash: Mapped[str | None] = mapped_column(String(32), nullable=True)
    dhash: Mapped[str | None] = mapped_column(String(32), nullable=True)
    page: Mapped[CandidatePage] = relationship(back_populates="images")
    match: Mapped[MatchResult | None] = relationship(
        back_populates="image", uselist=False, cascade="all, delete-orphan"
    )
    evidences: Mapped[list[Evidence]] = relationship(
        back_populates="image", cascade="all, delete-orphan"
    )


class MatchResult(Base):
    __tablename__ = "match_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    image_id: Mapped[int] = mapped_column(
        ForeignKey("candidate_images.id"), unique=True, index=True
    )
    phash_distance: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dhash_distance: Mapped[int | None] = mapped_column(Integer, nullable=True)
    strict_match: Mapped[bool] = mapped_column(default=False)
    clip_similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    match_type: Mapped[str] = mapped_column(String(16), default="REJECTED", index=True)
    image: Mapped[CandidateImage] = relationship(back_populates="match")


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(primary_key=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("candidate_pages.id"), index=True)
    image_id: Mapped[int | None] = mapped_column(
        ForeignKey("candidate_images.id"), nullable=True, index=True
    )
    type: Mapped[str] = mapped_column(String(40), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    reliability: Mapped[str] = mapped_column(String(16), default="medium")
    raw_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    page: Mapped[CandidatePage] = relationship(back_populates="evidences")
    image: Mapped[CandidateImage | None] = relationship(back_populates="evidences")
