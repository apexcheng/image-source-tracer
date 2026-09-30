import json
import logging
import time


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")


def log_event(event: str, **fields: object) -> None:
    payload = {"event": event, "ts": round(time.time(), 3), **fields}
    logging.getLogger("image_source_tracer").info(
        json.dumps(payload, ensure_ascii=False, default=str)
    )
