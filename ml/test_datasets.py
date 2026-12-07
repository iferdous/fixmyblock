"""Check stratification and leakage boundaries on synthetic label manifests."""

from collections import Counter

import pytest

from ml.categories import PHOTO_CATEGORIES
from ml.datasets import SPLITS, _category_targets, split_targets, stratified_splits
from ml.test_photo_manifest import row


def synthetic_labels(total=200):
    categories = tuple(PHOTO_CATEGORIES)
    labels = [
        row(
            photo_id=f"FMB-{index:03d}",
            filename=f"FMB-{index:03d}.jpg",
            category=categories[(index - 1) % len(categories)],
        )
        for index in range(1, total + 1)
    ]
    groups = {item["photo_id"]: f"scene-{index:03d}" for index, item in enumerate(labels, start=1)}
    return labels, groups


@pytest.mark.parametrize(
    ("total", "expected"),
    [
        (200, (140, 30, 30)),
        (350, (245, 52, 53)),
        (500, (350, 75, 75)),
    ],
)
def test_single_scene_split_sizes_and_stratification(total, expected):
    labels, groups = synthetic_labels(total)
    result = stratified_splits(labels, groups)

    assert tuple(split_targets(total).values()) == expected
    assert tuple(len(result[name]) for name in SPLITS) == expected
    assert not result["ambiguous"]
    assert result == stratified_splits(list(reversed(labels)), dict(reversed(list(groups.items()))))
    source_counts = Counter(item["category"] for item in labels)
    for split, ratio in zip(SPLITS, (0.7, 0.15, 0.15), strict=True):
        counts = Counter(item["category"] for item in result[split])
        assert counts.keys() == PHOTO_CATEGORIES.keys()
        for category in PHOTO_CATEGORIES:
            assert abs(counts[category] - ratio * source_counts[category]) <= 1


def test_eight_by_twenty_five_rounding_keeps_the_original_test_target():
    counts = Counter({f"class-{index}": 25 for index in range(8)})
    table = _category_targets(counts)
    assert tuple(sum(quotas[split] for quotas in table.values()) for split in SPLITS) == (
        140,
        30,
        30,
    )
    for quotas in table.values():
        assert sum(quotas.values()) == 25
        assert all(
            abs(quotas[split] - expected) <= 1
            for split, expected in zip(SPLITS, (17.5, 3.75, 3.75), strict=True)
        )


def test_mixed_category_scene_stays_together_and_ambiguity_stays_out():
    labels, groups = synthetic_labels()
    groups["FMB-002"] = groups["FMB-001"]
    labels.append(
        row(
            photo_id="FMB-201",
            filename="FMB-201.jpg",
            category="",
            ambiguous="yes",
            blur_needed="yes",
            exif_stripped="no",
        )
    )
    groups["FMB-201"] = groups["FMB-001"]
    result = stratified_splits(labels, groups)

    assert [item["photo_id"] for item in result["ambiguous"]] == ["FMB-201"]
    assert result["ambiguous"][0]["split"] == ""
    assignment = {item["photo_id"]: split for split in SPLITS for item in result[split]}
    assert len(assignment) == 200 and "FMB-201" not in assignment
    assert assignment["FMB-001"] == assignment["FMB-002"]
    scenes = [{groups[item["photo_id"]] for item in result[split]} for split in SPLITS]
    assert len(set.union(*scenes)) == sum(len(partition) for partition in scenes)


def test_rejects_below_the_dataset_floor_even_with_enough_examples_per_class():
    labels, groups = synthetic_labels(198)
    with pytest.raises(ValueError, match="200 eligible photos"):
        stratified_splits(labels, groups)


def test_rejects_a_rare_category_or_one_scene_repeated_many_times():
    labels, groups = synthetic_labels()
    for item in labels:
        if item["category"] == "pothole":
            groups[item["photo_id"]] = "scene-001"
    with pytest.raises(ValueError, match="pothole needs.*independent scenes"):
        stratified_splits(labels, groups)

    labels = [item for item in labels if item["category"] != "pothole"]
    with pytest.raises(ValueError, match="pothole needs at least 20 eligible photos"):
        stratified_splits(labels, groups)
