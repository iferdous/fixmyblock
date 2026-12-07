"""Summarize ranked classifications without joining predictions to public photo IDs."""

import math
from collections import Counter


def accuracy(correct: int, total: int) -> dict:
    if not total:
        raise ValueError("Accuracy requires at least one labelled photo.")
    rate = correct / total
    # Wilson intervals describe sampling uncertainty conditional on this image set design.
    z = 1.95996398454
    center = (rate + z**2 / (2 * total)) / (1 + z**2 / total)
    width = z * math.sqrt(rate * (1 - rate) / total + z**2 / (4 * total**2)) / (1 + z**2 / total)
    return {
        "correct": correct,
        "accuracy": rate,
        "wilson_95": [max(0.0, center - width), min(1.0, center + width)],
    }


def summarize_rankings(predictions: list[dict], categories: tuple[str, ...]) -> dict:
    baseline = [row for row in predictions if row["pool"] == "baseline"]
    challenge = [row for row in predictions if row["pool"] == "challenge"]
    matrix = {actual: dict.fromkeys(categories, 0) for actual in categories}
    hits = []
    for row in baseline:
        actual = row["category"]
        ranked = [label for label, _ in row["ranking"]]
        if len(ranked) != len(categories) or set(ranked) != set(categories):
            raise ValueError("Every ranking must contain each category exactly once.")
        matrix[actual][ranked[0]] += 1
        hits.append((actual == ranked[0], actual in ranked[:3]))

    per_category = {}
    for key in categories:
        true_positive = matrix[key][key]
        support = sum(matrix[key].values())
        predicted = sum(matrix[actual][key] for actual in categories)
        per_category[key] = {
            "n": support,
            "predicted": predicted,
            "true_positive": true_positive,
            "precision": true_positive / predicted if predicted else None,
            "recall": true_positive / support if support else None,
            "f1": 2 * true_positive / (support + predicted) if support + predicted else None,
        }

    forced_challenge = Counter(row["ranking"][0][0] for row in challenge)
    confusions = sorted(
        (
            {"actual": actual, "predicted": guess, "count": count}
            for actual, guesses in matrix.items()
            for guess, count in guesses.items()
            if count and actual != guess
        ),
        key=lambda row: (-row["count"], row["actual"], row["predicted"]),
    )
    return {
        "n": len(baseline),
        "top1": accuracy(sum(hit[0] for hit in hits), len(baseline)),
        "top3": accuracy(sum(hit[1] for hit in hits), len(baseline)),
        "per_category": per_category,
        "confusion_matrix": matrix,
        "common_confusions": confusions,
        "challenge": {
            "n": len(challenge),
            "forced_top1_counts": {key: forced_challenge[key] for key in categories},
        },
    }
