from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    serpapi_api_key: str = ""
    http_proxy: str = ""
    https_proxy: str = ""
    request_timeout_seconds: float = 20
    max_candidate_pages: int = 300
    max_images_per_page: int = 80
    crawl_concurrency: int = 8
    max_pages_per_domain: int = 8
    min_image_width: int = 96
    min_image_height: int = 96
    phash_max_distance: int = 10
    dhash_max_distance: int = 10
    clip_model: str = "ViT-B-32"
    clip_pretrained: str = "laion2b_s34b_b79k"
    clip_similarity_threshold: float = 0.78
    clip_batch_size: int = 16
    similar_archive_top_n: int = 30
    common_crawl_batch_size: int = 6
    enable_wayback: bool = True
    enable_common_crawl: bool = True
    archive_request_interval_seconds: float = 1.5
    database_url: str = "sqlite:///./data/image_source_tracer.db"
    data_dir: Path = Path("./data")
    cache_dir: Path = Path("./data/cache")
    enable_playwright_fallback: bool = True

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "uploads").mkdir(parents=True, exist_ok=True)
        for name in ("html", "images", "embeddings", "providers", "archives"):
            (self.cache_dir / name).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
