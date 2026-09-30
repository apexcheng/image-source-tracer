from dataclasses import dataclass, field
from datetime import datetime


@dataclass(slots=True)
class ProviderCandidate:
    provider: str
    source_page_url: str
    image_url: str | None = None
    thumbnail_url: str | None = None
    title: str | None = None
    domain: str | None = None
    provider_date: datetime | None = None
    provider_rank: int | None = None
    metadata: dict = field(default_factory=dict)


class ReverseImageProvider:
    async def search(self, image_path):
        raise NotImplementedError
