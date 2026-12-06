from collections.abc import Iterable
from typing import Any

import numpy as np
from app.services.embeddings import EmbeddingService


class FakeModel:
    def __init__(self, vectors: list[list[float]]) -> None:
        self._vectors = vectors
        self.calls: list[tuple[list[str], int]] = []

    def embed(self, texts: list[str], batch_size: int = 64) -> Iterable[np.ndarray]:
        self.calls.append((texts, batch_size))
        for vector in self._vectors:
            yield np.asarray(vector, dtype=np.float32)


def service_with(vectors: list[list[float]]) -> tuple[EmbeddingService, FakeModel]:
    service = EmbeddingService("fake-model")
    model = FakeModel(vectors)
    service._model = model  # type: ignore[assignment]
    return service, model


def test_embed_normalises_each_vector() -> None:
    service, model = service_with([[3.0, 4.0], [0.0, 0.0]])
    vectors = service.embed(["a", "b"], batch_size=8)

    assert np.allclose(vectors[0], [0.6, 0.8])
    assert vectors[1] == [0.0, 0.0]
    assert model.calls == [(["a", "b"], 8)]


def test_embed_one_returns_a_single_normalised_vector() -> None:
    service, _ = service_with([[1.0, 0.0]])
    assert service.embed_one("a ticket") == [1.0, 0.0]


def test_embed_empty_batch_does_not_touch_the_model() -> None:
    service = EmbeddingService("fake-model")
    model = FakeModel([])
    service._model = model  # type: ignore[assignment]

    assert service.embed([]) == []
    assert model.calls == []


def test_model_is_loaded_once_with_configured_threads(monkeypatch: Any) -> None:
    service = EmbeddingService("fake-model", threads=2)
    created: list[tuple[str, int | None]] = []

    def fake_text_embedding(model_name: str, threads: int | None = None) -> FakeModel:
        created.append((model_name, threads))
        return FakeModel([[1.0]])

    monkeypatch.setattr("app.services.embeddings.TextEmbedding", fake_text_embedding)
    service.embed(["a"])
    service.embed(["b"])

    assert created == [("fake-model", 2)]
