"""Unit tests for the Stage 9 20-description text-mode evaluation fixture."""

from ml.eval_text import TEXT_EVAL_CASES, keyword_rank
from ml.prompts import TEXT_PROMPTS_V1


def test_text_eval_covers_all_eight_routes_with_twenty_cases():
    assert len(TEXT_EVAL_CASES) == 20
    categories = {case["category"] for case in TEXT_EVAL_CASES}
    assert categories == set(TEXT_PROMPTS_V1)
    assert len(TEXT_PROMPTS_V1) == 8


def test_keyword_baseline_ranks_explicit_pothole_first():
    ranked = keyword_rank("Huge pothole in the asphalt road")
    assert ranked[0][0] == "pothole"
