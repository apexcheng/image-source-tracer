from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from image_source_tracer.config import get_settings
from image_source_tracer.storage.models import Base

settings = get_settings()
engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db() -> None:
    Base.metadata.create_all(engine)
