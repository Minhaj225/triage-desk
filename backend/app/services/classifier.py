"""Load the committed classifier artifact and predict ticket categories."""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Any, Protocol, cast

import joblib
import numpy as np
from ml.taxonomy import CATEGORIES

from app.config import get_settings
from app.services.embeddings import EmbeddingService, get_embedder
from app.services.text_prep import prepare_text


class ClassifierError(RuntimeError):
    """The artifact is missing, unreadable or incompatible with the taxonomy."""


class SupportsPredictProba(Protocol):
    classes_: np.ndarray

    def predict_proba(self, X: np.ndarray) -> np.ndarray: ...


@dataclass(frozen=True, slots=True)
class Alternative:
    category: str
    probability: float


@dataclass(frozen=True, slots=True)
class Prediction:
    category: str
    confidence: float
    threshold: float
    alternatives: tuple[Alternative, ...]
    version: str

    @property
    def is_confident(self) -> bool:
        return self.confidence >= self.threshold


class ClassifierService:
    """One loaded artifact; the underlying ONNX embedder is shared per process."""

    def __init__(
        self,
        artifact_path: Path,
        *,
        embedder: EmbeddingService | None = None,
    ) -> None:
        self._artifact_path = artifact_path
        self._embedder = embedder
        self._artifact: dict[str, Any] | None = None
        self._lock = Lock()

    def _load(self) -> dict[str, Any]:
        with self._lock:
            if self._artifact is not None:
                return self._artifact
            if not self._artifact_path.exists():
                raise ClassifierError(f"classifier artifact not found: {self._artifact_path}")
            try:
                artifact = joblib.load(self._artifact_path)
            except (OSError, ValueError) as exc:
                raise ClassifierError(f"cannot load classifier artifact: {exc}") from exc
            if not isinstance(artifact, dict) or "model" not in artifact:
                raise ClassifierError("classifier artifact has an unexpected shape")
            classes = [str(label) for label in artifact.get("classes", [])]
            if sorted(classes) != sorted(CATEGORIES):
                raise ClassifierError("classifier classes do not match the taxonomy")
            self._artifact = artifact
            return artifact

    @property
    def version(self) -> str:
        return str(self._load().get("version", "unknown"))

    @property
    def confidence_threshold(self) -> float:
        return float(self._load().get("confidence_threshold", 0.0))

    @property
    def _model(self) -> SupportsPredictProba:
        return cast(SupportsPredictProba, self._load()["model"])

    def predict(self, subject: str, body: str) -> Prediction:
        """Clean, embed and classify one ticket in a single call."""
        text = prepare_text(subject, body)
        embedder = self._embedder or get_embedder()
        return self.predict_from_embedding(embedder.embed_one(text))

    def predict_from_embedding(self, embedding: Sequence[float]) -> Prediction:
        """Classify an already-embedded text (the pipeline embeds once for dedupe)."""
        artifact = self._load()
        vector = np.asarray([embedding], dtype=np.float32)
        probabilities = self._model.predict_proba(vector)[0]
        classes = [str(label) for label in artifact["classes"]]
        ranked = sorted(
            zip(classes, (float(value) for value in probabilities), strict=True),
            key=lambda item: item[1],
            reverse=True,
        )
        top = ranked[0]
        return Prediction(
            category=top[0],
            confidence=top[1],
            threshold=self.confidence_threshold,
            alternatives=tuple(
                Alternative(category=category, probability=probability)
                for category, probability in ranked[:3]
            ),
            version=str(artifact.get("version", "unknown")),
        )


@lru_cache
def get_classifier() -> ClassifierService:
    return ClassifierService(get_settings().classifier_path_resolved)
