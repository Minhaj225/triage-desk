from collections import Counter

from ml.prepare_data import generate_examples, load_splits
from ml.taxonomy import CATEGORIES


def test_generator_is_balanced_and_deterministic() -> None:
    first = generate_examples()
    second = generate_examples()

    assert first == second
    counts = Counter(example.category for example in first)
    assert set(counts) == set(CATEGORIES)
    assert min(counts.values()) >= 200
    assert len({example.text for example in first}) == len(first)


def test_split_is_stratified_and_has_no_leakage() -> None:
    splits = load_splits()

    total = len(splits.train) + len(splits.validation) + len(splits.test)
    assert total == len(generate_examples())
    for category in CATEGORIES:
        for partition in (splits.train, splits.validation, splits.test):
            assert any(example.category == category for example in partition)

    train_texts = {example.text for example in splits.train}
    test_texts = {example.text for example in splits.test}
    validation_texts = {example.text for example in splits.validation}
    assert not train_texts & test_texts
    assert not train_texts & validation_texts
    assert not validation_texts & test_texts


def test_split_sizes_are_close_to_70_15_15() -> None:
    splits = load_splits()
    total = sum(splits.counts().values())

    assert 0.68 <= len(splits.train) / total <= 0.72
    assert 0.13 <= len(splits.validation) / total <= 0.17
    assert 0.13 <= len(splits.test) / total <= 0.17
