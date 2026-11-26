"""Sweep duplicate-detection thresholds over the labelled pair set.

The pair set (`ml/dedupe_pairs.jsonl`) contains 60 paraphrase/near-duplicate
pairs and 60 same-category-but-different-issue pairs. Similarity is cosine over
the same normalized embeddings the pipeline uses.

Run after `ml/evaluate.py`; `make eval` does both and the result is written into
the "Duplicate detection" section of `docs/eval.md`.
"""

import json
from pathlib import Path
from typing import Any, Final

import numpy as np
from app.config import get_settings
from app.services.embeddings import EmbeddingService

from ml.evaluate import DEDUPE_MARKER, EVAL_PATH

PAIRS_PATH: Final = Path(__file__).with_name("dedupe_pairs.jsonl")
THRESHOLDS: Final = tuple(round(0.70 + step * 0.01, 2) for step in range(26))
TARGET_PRECISION: Final = 0.95


def load_pairs() -> list[dict[str, Any]]:
    pairs: list[dict[str, Any]] = []
    with PAIRS_PATH.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                pairs.append(json.loads(line))
    if not pairs:
        raise RuntimeError(f"no labelled pairs found in {PAIRS_PATH}")
    return pairs


def sweep(
    thresholds: tuple[float, ...], labels: np.ndarray, similarities: np.ndarray
) -> list[dict[str, float]]:
    rows: list[dict[str, float]] = []
    for threshold in thresholds:
        predicted = similarities >= threshold
        true_positive = int(np.sum(predicted & (labels == 1)))
        false_positive = int(np.sum(predicted & (labels == 0)))
        false_negative = int(np.sum(~predicted & (labels == 1)))
        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive
            else 0.0
        )
        recall = (
            true_positive / (true_positive + false_negative)
            if true_positive + false_negative
            else 0.0
        )
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        rows.append(
            {
                "threshold": threshold,
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "false_positives": float(false_positive),
            }
        )
    return rows


def choose_threshold(rows: list[dict[str, float]]) -> dict[str, float]:
    """Favour precision: a wrong merge is worse than a missed duplicate."""
    precise = [row for row in rows if row["precision"] >= TARGET_PRECISION and row["recall"] > 0.0]
    if precise:
        return max(precise, key=lambda row: (row["recall"], row["threshold"]))
    return max(rows, key=lambda row: (row["f1"], row["precision"], row["threshold"]))


def render_section(rows: list[dict[str, float]], chosen: dict[str, float], pair_count: int) -> str:
    table = "\n".join(
        (
            f"| {row['threshold']:.2f} | {row['precision']:.3f} | {row['recall']:.3f} | "
            f"{row['f1']:.3f} | {int(row['false_positives'])} |"
            + (" **chosen** |" if row["threshold"] == chosen["threshold"] else " |")
        )
        for row in rows
    )
    return f"""The pair set has {pair_count} labelled pairs: 60 paraphrases/near-duplicates
and 60 same-category-but-different-issue pairs. Cosine similarity uses the same
normalized `bge-small-en-v1.5` embeddings as the classifier.

Threshold selection favours precision: the lowest false-positive rate wins, and
only among thresholds with precision >= {TARGET_PRECISION:.0%} is recall
maximised. If no threshold reaches that precision, the best F1 wins.

**Selected `DEDUPE_THRESHOLD`: {chosen["threshold"]:.2f}**
(precision {chosen["precision"]:.3f}, recall {chosen["recall"]:.3f},
F1 {chosen["f1"]:.3f}, false positives {int(chosen["false_positives"])} of 60).

| Threshold | Precision | Recall | F1 | False positives | |
| --- | --- | --- | --- | --- | --- |
{table}

The absolute numbers are optimistic because the pairs are synthetic and reuse
vocabulary from the generator. At production scale, re-tune on real duplicates
before trusting a threshold; the pair set is small enough that one pair moves
precision by ~2 points.
"""


def main() -> None:
    pairs = load_pairs()
    if len(pairs) < 100:
        raise RuntimeError(f"need at least 100 labelled pairs, found {len(pairs)}")
    unknown_labels = {pair["label"] for pair in pairs} - {0, 1}
    if unknown_labels:
        raise RuntimeError(f"unexpected labels: {sorted(unknown_labels)}")

    embedder = EmbeddingService(get_settings().embedding_model)
    texts = sorted({pair["text_a"] for pair in pairs} | {pair["text_b"] for pair in pairs})
    vectors = dict(zip(texts, embedder.embed(texts), strict=True))

    labels = np.array([int(pair["label"]) for pair in pairs])
    similarities = np.array(
        [float(np.dot(vectors[pair["text_a"]], vectors[pair["text_b"]])) for pair in pairs]
    )

    rows = sweep(THRESHOLDS, labels, similarities)
    chosen = choose_threshold(rows)
    section = render_section(rows, chosen, len(pairs))

    if not EVAL_PATH.exists():
        raise RuntimeError(f"{EVAL_PATH} is missing; run `python -m ml.evaluate` first")
    markdown = EVAL_PATH.read_text(encoding="utf-8")
    if DEDUPE_MARKER not in markdown:
        raise RuntimeError(f"marker {DEDUPE_MARKER} not found in {EVAL_PATH}")
    EVAL_PATH.write_text(markdown.replace(DEDUPE_MARKER, section), encoding="utf-8")

    print(f"wrote dedupe section to {EVAL_PATH}")
    print(
        f"chosen threshold={chosen['threshold']:.2f} precision={chosen['precision']:.3f} "
        f"recall={chosen['recall']:.3f} f1={chosen['f1']:.3f}"
    )


if __name__ == "__main__":
    main()
