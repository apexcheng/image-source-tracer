from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from image_source_tracer.config import Settings


class ClipEmbedder:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._model = None
        self._preprocess = None
        self._device = None

    @property
    def device(self) -> str:
        self._ensure_model()
        return str(self._device)

    def _ensure_model(self) -> None:
        if self._model is not None:
            return
        import open_clip
        import torch

        self._device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self._model, _, self._preprocess = open_clip.create_model_and_transforms(
            self.settings.clip_model,
            pretrained=self.settings.clip_pretrained,
            device=self._device,
        )
        self._model.eval()

    def _cache_path(self, image_path: Path) -> Path:
        digest = hashlib.sha256(image_path.read_bytes()).hexdigest()
        return self.settings.cache_dir / "embeddings" / f"{digest}.npy"

    def embed_paths(self, paths: list[Path]) -> np.ndarray:
        self._ensure_model()
        import torch
        from PIL import Image

        vectors: list[np.ndarray | None] = [None] * len(paths)
        missing: list[tuple[int, Path, Path]] = []
        for idx, path in enumerate(paths):
            cache = self._cache_path(path)
            if cache.exists():
                vectors[idx] = np.load(cache)
            else:
                missing.append((idx, path, cache))
        if missing:
            batch_size = max(1, self.settings.clip_batch_size)
            for start in range(0, len(missing), batch_size):
                group = missing[start : start + batch_size]
                tensors = [
                    self._preprocess(Image.open(path).convert("RGB")) for _, path, _ in group
                ]
                batch = torch.stack(tensors).to(self._device)
                with torch.inference_mode():
                    emb = self._model.encode_image(batch)
                    emb = emb / emb.norm(dim=-1, keepdim=True)
                data = emb.detach().cpu().numpy().astype(np.float32)
                for (idx, _, cache), vector in zip(group, data, strict=True):
                    np.save(cache, vector)
                    vectors[idx] = vector
        return np.stack([v for v in vectors if v is not None])

    def similarities(self, reference: Path, candidates: list[Path]) -> list[float]:
        if not candidates:
            return []
        vectors = self.embed_paths([reference, *candidates])
        reference_vector = vectors[0]
        return [float(reference_vector @ vector) for vector in vectors[1:]]
