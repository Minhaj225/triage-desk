from pathlib import Path

import joblib
import numpy as np
import pytest
from app.services.classifier import ClassifierError, ClassifierService, Prediction
from ml.taxonomy import CATEGORIES
from sklearn.linear_model import LogisticRegression


class FakeEmbedder:
    """Maps a keyword in the text to a one-hot vector for the tiny fixture model."""

    def embed_one(self, text: str) -> list[float]:
        lowered = text.lower()
        for index, category in enumerate(CATEGORIES):
            if category.replace("_", " ") in lowered:
                return [1.0 if position == index else 0.0 for position in range(len(CATEGORIES))]
        return [
            1.0 if position == len(CATEGORIES) - 1 else 0.0 for position in range(len(CATEGORIES))
        ]


def write_fixture_model(path: Path) -> None:
    features = np.eye(len(CATEGORIES), dtype=np.float32)
    model = LogisticRegression(max_iter=1000)
    model.fit(features, list(CATEGORIES))
    joblib.dump(
        {
            "version": "classifier-test",
            "embedding_model": "fake",
            "classes": list(model.classes_),
            "model": model,
            "confidence_threshold": 0.2,
        },
        path,
    )


def test_predict_returns_top_three_and_version(tmp_path: Path) -> None:
    artifact = tmp_path / "fixture.joblib"
    write_fixture_model(artifact)
    classifier = ClassifierService(artifact, embedder=FakeEmbedder())  # type: ignore[arg-type]

    prediction: Prediction = classifier.predict("Refund request", "Please return the payment")

    assert prediction.category == "refund"
    assert 0.0 < prediction.confidence <= 1.0
    assert prediction.threshold == 0.2
    assert prediction.is_confident
    assert prediction.version == "classifier-test"
    assert len(prediction.alternatives) == 3
    assert prediction.alternatives[0].category == "refund"
    assert prediction.alternatives[0].probability == pytest.approx(prediction.confidence)


def test_missing_artifact_raises(tmp_path: Path) -> None:
    classifier = ClassifierService(tmp_path / "absent.joblib", embedder=FakeEmbedder())  # type: ignore[arg-type]
    with pytest.raises(ClassifierError):
        classifier.predict("subject", "body")


def test_taxonomy_mismatch_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.joblib"
    joblib.dump({"version": "x", "classes": ["billing"], "model": object()}, path)
    classifier = ClassifierService(path, embedder=FakeEmbedder())  # type: ignore[arg-type]
    with pytest.raises(ClassifierError):
        classifier.predict("subject", "body")
