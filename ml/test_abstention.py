"""Exercise the validation-only selection rule and its locked test accounting."""

from ml.abstention import choose_rule, rule_metrics


def row(category, winner, match_score, contrast_margin):
    return {
        "category": category,
        "ranking": [(winner, match_score)],
        "match_score": match_score,
        "contrast_margin": contrast_margin,
    }


def test_control_contrast_separates_examples_that_match_score_cannot():
    validation = [
        row("pothole", "pothole", 0.8, 0.2),
        row("streetlight", "streetlight", 0.7, 0.1),
        row("sidewalk", "pothole", 0.7, 0.05),
        row("unsupported", "pothole", 0.99, -0.05),
    ]
    rule = choose_rule(validation)
    assert rule == {"signal": "contrast_margin", "minimum": 0.1}
    assert choose_rule(validation, signals=("match_score",))["signal"] is None

    test = [row("unsupported", "streetlight", 0.9, 0.25), row("pothole", "pothole", 0.9, 0.15)]
    test_metrics = rule_metrics(test, rule)
    assert test_metrics["unsupported_accepted"] == 1
    assert test_metrics["supported_correct_accepted"] == 1


def test_requires_controls_and_at_least_half_the_supported_validation_examples():
    one = row("pothole", "pothole", 0.8, 0.2)
    assert choose_rule([one]) == {"signal": None, "minimum": None}
    validation = [
        one,
        row("streetlight", "pothole", 0.7, -0.1),
        row("graffiti", "pothole", 0.7, -0.1),
        row("unsupported", "pothole", 0.99, -0.05),
    ]
    assert choose_rule(validation) == {"signal": None, "minimum": None}
