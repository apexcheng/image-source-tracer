from fastapi import FastAPI

from image_source_tracer.api.routes import router
from image_source_tracer.logging import configure_logging
from image_source_tracer.storage.db import init_db

configure_logging()
app = FastAPI(title="Image Source Tracer", version="0.1.0")
app.include_router(router)


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
