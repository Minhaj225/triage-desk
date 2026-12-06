"""Lazy fastembed wrapper with L2-normalised vectors."""

from collections.abc import Iterable, Sequence
from functools import lru_cache
from threading import Lock

import numpy as np
from fastembed import TextEmbedding

from app.config import get_settings

DEFAULT_BATCH_SIZE = 64


class EmbeddingService:
    """Wraps one ONNX embedding model.

    The model is loaded on first use (fastembed downloads it into the Hugging
    Face cache if needed), so importing the app and running unit tests stays
    cheap.
    """

    def __init__(self, model_name: str, threads: int | None = None) -> None:
        self.model_name = model_name
        self.threads = threads
        self._model: TextEmbedding | None = None
        self._lock = Lock()

    def _get_model(self) -> TextEmbedding:
        with self._lock:
            if self._model is None:
                self._model = TextEmbedding(model_name=self.model_name, threads=self.threads)
            return self._model

    @staticmethod
    def _normalise(vector: Iterable[float]) -> list[float]:
        array = np.asarray(vector, dtype=np.float32)
        norm = float(np.linalg.norm(array))
        if norm == 0.0:
            return [float(value) for value in array]
        return [float(value) for value in array / norm]

    def embed(
        self, texts: Sequence[str], *, batch_size: int = DEFAULT_BATCH_SIZE
    ) -> list[list[float]]:
        """Embed a batch, returning one normalised vector per input."""
        if not texts:
            return []
        vectors = self._get_model().embed(list(texts), batch_size=batch_size)
        return [self._normalise(vector) for vector in vectors]

    def embed_one(self, text: str) -> list[float]:
        """Embed a single string (used by the worker hot path)."""
        return self.embed([text])[0]

    @property
    def dimensions(self) -> int:
        return 384


@lru_cache
def get_embedder() -> EmbeddingService:
    """Process-wide singleton; the model is heavy and must not be reloaded per call."""
    settings = get_settings()
    return EmbeddingService(settings.embedding_model, threads=settings.embedding_threads)
