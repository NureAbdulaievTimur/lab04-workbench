"""Unit tests for the System Usability Scale (SUS) calculator."""

from __future__ import annotations

import pytest

from eval.sus import evaluate_csv, sus_score


def test_sus_score_extremes_and_example_csv() -> None:
    assert sus_score([5, 1, 5, 1, 5, 1, 5, 1, 5, 1]) == 100.0
    assert sus_score([1, 5, 1, 5, 1, 5, 1, 5, 1, 5]) == 0.0
    assert sus_score([3, 3, 3, 3, 3, 3, 3, 3, 3, 3]) == 50.0

    with pytest.raises(ValueError):
        sus_score([5, 1, 5])

    with pytest.raises(ValueError):
        sus_score([6, 1, 5, 1, 5, 1, 5, 1, 5, 1])

    summary = evaluate_csv("eval/sus_example.csv")
    assert summary["count"] == 4
    assert summary["mean"] > 70.0
