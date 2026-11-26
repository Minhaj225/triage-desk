"""Train the ticket classifier and write the committed artifact.

Run with `make train` (equivalent to `python -m ml.train` from `backend/`).
The test split is never touched here: the confidence threshold is selected on
validation, and `ml/evaluate.py` reports test metrics once.
"""

import json
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import joblib
import numpy as np
from app.config import BACKEND_DIR, get_settings
from app.services.embeddings import EmbeddingService
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score

from ml.prepare_data import Example, Splits, load_splits
from ml.taxonomy import CATEGORIES

MODEL_VERSION: Final = "classifier-v1"
THRESHOLD_GRID: Final = tuple(round(0.30 + step * 0.01, 2) for step in range(66))
MIN_COVERAGE: Final = 0.75


def git_sha() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            check=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return result.stdout.strip() or "unknown"


def embed_examples(
    embedder: EmbeddingService, examples: Sequence[Example]
) -> tuple[np.ndarray, np.ndarray]:
    texts = [example.text for example in examples]
    labels = np.array([example.category for example in examples])
    vectors = np.asarray(embedder.embed(texts), dtype=np.float32)
    return vectors, labels


def select_threshold(
    probabilities: np.ndarray, labels: np.ndarray, classes: list[str]
) -> tuple[float, float, float]:
    """Pick the threshold that maximises validation macro-F1 at >=75% coverage.

    Predictions below the threshold are routed to `other`, mirroring how the
    pipeline will treat low-confidence results. Ties prefer the higher
    threshold, which keeps more predictions out of the fallback class.
    """
    predicted = np.asarray(classes)[np.argmax(probabilities, axis=1)]
    confidence = probabilities.max(axis=1)
    fallback_index = classes.index("other")

    best: tuple[float, float, float] | None = None
    for threshold in THRESHOLD_GRID:
        accepted = confidence >= threshold
        coverage = float(accepted.mean())
        if coverage < MIN_COVERAGE:
            continue
        routed = predicted.copy()
        routed[~accepted] = "other"
        macro_f1 = float(f1_score(labels, routed, labels=classes, average="macro", zero_division=0))
        if best is None or (macro_f1, threshold) > (best[1], best[0]):
            best = (threshold, macro_f1, coverage)

    if best is None:
        threshold = float(THRESHOLD_GRID[0])
        routed = predicted.copy()
        routed[confidence < threshold] = classes[fallback_index]
        macro_f1 = float(f1_score(labels, routed, labels=classes, average="macro", zero_division=0))
        return threshold, macro_f1, float((confidence >= threshold).mean())
    return best


def main() -> None:
    settings = get_settings()
    splits: Splits = load_splits()
    embedder = EmbeddingService(settings.embedding_model)

    x_train, y_train = embed_examples(embedder, splits.train)
    x_val, y_val = embed_examples(embedder, splits.validation)

    model = LogisticRegression(
        class_weight="balanced",
        max_iter=2000,
        random_state=42,
    )
    model.fit(x_train, y_train)

    probabilities = model.predict_proba(x_val)
    classes = [str(label) for label in model.classes_]
    threshold, val_macro_f1, coverage = select_threshold(probabilities, y_val, classes)
    val_accuracy = float((np.asarray(classes)[np.argmax(probabilities, axis=1)] == y_val).mean())

    trained_at = datetime.now(UTC).isoformat(timespec="seconds")
    artifact_path = settings.classifier_path_resolved
    artifact_path.parent.mkdir(parents=True, exist_ok=True)

    artifact = {
        "version": MODEL_VERSION,
        "embedding_model": settings.embedding_model,
        "taxonomy": list(CATEGORIES),
        "classes": classes,
        "model": model,
        "confidence_threshold": threshold,
        "trained_at": trained_at,
        "git_sha": git_sha(),
    }
    joblib.dump(artifact, artifact_path)

    metadata = {
        "version": MODEL_VERSION,
        "artifact": str(artifact_path.relative_to(BACKEND_DIR)),
        "embedding_model": settings.embedding_model,
        "taxonomy": list(CATEGORIES),
        "trained_at": trained_at,
        "git_sha": artifact["git_sha"],
        "random_seed": 42,
        "split_strategy": "stratified 70/15/15, fixed seed, exact-text de-duplication",
        "split_sizes": splits.counts(),
        "confidence_threshold": threshold,
        "threshold_rule": (
            f"maximise validation macro-F1 with coverage >= {MIN_COVERAGE:.0%}; "
            "predictions below the threshold fall back to 'other'"
        ),
        "validation": {
            "macro_f1": round(val_macro_f1, 4),
            "accuracy": round(val_accuracy, 4),
            "coverage_at_threshold": round(coverage, 4),
        },
        "data_source": "synthetic generator (ml/prepare_data.py); not real-world accuracy",
    }
    metadata_path: Path = artifact_path.with_name("metadata.json")
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

    print(f"artifact: {artifact_path}")
    print(f"metadata: {metadata_path}")
    print(
        f"validation macro-F1={val_macro_f1:.3f} accuracy={val_accuracy:.3f} "
        f"threshold={threshold:.2f} coverage={coverage:.2%}"
    )


if __name__ == "__main__":
    main()
