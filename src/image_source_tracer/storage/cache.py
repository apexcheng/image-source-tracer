import hashlib
import json
from pathlib import Path


class FileCache:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def key_path(self, key: str, suffix: str = ".json") -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self.root / f"{digest}{suffix}"

    def get_json(self, key: str):
        path = self.key_path(key)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def set_json(self, key: str, value) -> Path:
        path = self.key_path(key)
        path.write_text(
            json.dumps(value, ensure_ascii=False, default=str),
            encoding="utf-8",
        )
        return path
