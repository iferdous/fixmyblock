"""Build deterministic scene-disjoint supervised splits for the frozen photo taxonomy."""

from collections import Counter, defaultdict
from random import Random

from .categories import PHOTO_CATEGORIES

SEED = 42
MIN_PER_CATEGORY = 20
MIN_PHOTOS = 200
SPLIT_RECIPE = "group-stratified-v1"
WEIGHTS = {"train": 70, "val": 15, "test": 15}
SPLITS = tuple(WEIGHTS)


def split_targets(total: int) -> dict[str, int]:
    """Allocate whole rows by largest remainder, favoring the held-out test on ties."""
    targets = {split: total * weight // 100 for split, weight in WEIGHTS.items()}
    remaining = total - sum(targets.values())
    remainder_order = sorted(
        reversed(SPLITS), key=lambda split: total * WEIGHTS[split] % 100, reverse=True
    )
    for split in remainder_order[:remaining]:
        targets[split] += 1
    return targets


def _category_targets(counts: Counter) -> dict[str, dict[str, int]]:
    targets = {category: split_targets(size) for category, size in counts.items()}
    global_targets = split_targets(counts.total())
    differences = {
        split: global_targets[split] - sum(target[split] for target in targets.values())
        for split in SPLITS
    }

    def cost(category: str, split: str, change: int) -> int:
        # Moving one row out of a rounded allocation should distort the class as little as possible.
        error = targets[category][split] * 100 - counts[category] * WEIGHTS[split]
        return (error + change * 100) ** 2 - error**2

    while any(difference > 0 for difference in differences.values()):
        _, category, source, destination = min(
            (
                cost(category, source, -1) + cost(category, destination, 1),
                category,
                source,
                destination,
            )
            for category in targets
            for source in SPLITS
            if differences[source] < 0 and targets[category][source] > 1
            for destination in SPLITS
            if differences[destination] > 0
        )
        targets[category][source] -= 1
        targets[category][destination] += 1
        differences[source] += 1
        differences[destination] -= 1
    return targets


def stratified_splits(
    labels: list[dict[str, str]], scene_groups: dict[str, str]
) -> dict[str, list[dict[str, str]]]:
    """Allocate whole scenes and preserve category representation in each partition."""
    by_scene = defaultdict(list)
    partitions = {split: [] for split in (*SPLITS, "ambiguous")}
    for row in labels:
        if row["ambiguous"] == "yes":
            partitions["ambiguous"].append(row.copy())
            continue
        by_scene[scene_groups[row["photo_id"]]].append(row)

    scene_counts = {
        scene: Counter(row["category"] for row in rows) for scene, rows in by_scene.items()
    }
    counts = Counter(row["category"] for rows in by_scene.values() for row in rows)
    remaining = Counter(
        category for labels_in_scene in scene_counts.values() for category in labels_in_scene
    )
    for category in PHOTO_CATEGORIES:
        if counts[category] < MIN_PER_CATEGORY or remaining[category] < len(SPLITS):
            raise ValueError(
                f"{category} needs at least {MIN_PER_CATEGORY} eligible photos and "
                f"{len(SPLITS)} independent scenes before splitting."
            )
    if counts.total() < MIN_PHOTOS:
        raise ValueError(f"The supervised split needs {MIN_PHOTOS} eligible photos in total.")

    targets = _category_targets(counts)
    allocated = {split: Counter() for split in SPLITS}
    scenes = sorted(by_scene)
    Random(SEED).shuffle(scenes)
    # Large groups can move several class quotas at once. Place them before single-photo scenes.
    scenes.sort(key=lambda scene: len(by_scene[scene]), reverse=True)

    for scene in scenes:
        class_counts = scene_counts[scene]
        remaining.subtract(class_counts.keys())
        candidates = [
            split
            for split in SPLITS
            if all(
                sum(not allocated[other][category] for other in SPLITS if other != split)
                <= remaining[category]
                for category in class_counts
            )
        ]
        if not candidates:
            raise ValueError(
                "The scene groups cannot cover all labels in each split with this allocation. "
                "Add independent scenes and review the group assignments."
            )
        # Minimize the increase in squared deviation from each class's target.
        split = min(
            candidates,
            key=lambda candidate: sum(
                size * (2 * (allocated[candidate][category] - targets[category][candidate]) + size)
                for category, size in class_counts.items()
            ),
        )
        allocated[split].update(class_counts)
        partitions[split].extend(row | {"split": split} for row in by_scene[scene])

    for rows in partitions.values():
        rows.sort(key=lambda row: row["photo_id"])
    return partitions
