"""Measure selective routing without interpreting relative CLIP scores as probabilities."""

CONTROL_PROMPTS = {
    "ordinary_parking": (
        "a photo of an ordinary parked working car at a curb",
        "a photo of cars parked normally along a city street",
    ),
    "intact_lighting": (
        "a photo of an intact street lamp in the daytime",
        "a photo of a working street light illuminating the street at night",
    ),
    "intact_surfaces": (
        "a photo of a painted speed bump across an intact road",
        "a photo of an intact pedestrian sidewalk along a street",
    ),
    "routine_work": (
        "a photo of a marked construction work area with traffic cones",
        "a photo of trash bins set out for regular collection",
    ),
}

EVIDENCE = ("match_score", "contrast_margin")


def rule_metrics(rows: list[dict], rule: dict) -> dict:
    positives = [row for row in rows if row["category"] != "unsupported"]
    controls = [row for row in rows if row["category"] == "unsupported"]
    signal = rule["signal"]
    accepted = [row for row in rows if signal is not None and row[signal] >= rule["minimum"]]
    kept = [row for row in accepted if row["category"] != "unsupported"]
    correct = sum(row["ranking"][0][0] == row["category"] for row in kept)
    return {
        "supported_n": len(positives),
        "supported_accepted": len(kept),
        "supported_correct_accepted": correct,
        "accuracy_among_accepted_supported": correct / len(kept) if kept else None,
        "unsupported_n": len(controls),
        "unsupported_accepted": len(accepted) - len(kept),
    }


def choose_rule(rows: list[dict], *, signals: tuple[str, ...] = EVIDENCE) -> dict:
    """On validation only, compare simple signals under a predeclared coverage floor."""
    confirmation = {"signal": None, "minimum": None}
    if not any(row["category"] == "unsupported" for row in rows):
        return confirmation
    results = []
    for index, signal in enumerate(signals):
        for minimum in sorted({row[signal] for row in rows}):
            rule = {"signal": signal, "minimum": minimum}
            metrics = rule_metrics(rows, rule)
            kept = metrics["supported_accepted"]
            if (
                kept
                and 2 * kept >= metrics["supported_n"]
                and kept == metrics["supported_correct_accepted"]
                and metrics["unsupported_accepted"] == 0
            ):
                results.append((-kept, index, -minimum, rule))
    return min(results)[3] if results else confirmation
