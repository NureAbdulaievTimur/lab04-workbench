"""System Usability Scale (SUS) calculator for workbench evaluation."""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Sequence


def sus_score(answers: Sequence[int]) -> float:
    """Computes the SUS score (0-100) from 10 Likert responses (1-5)."""
    if len(answers) != 10:
        raise ValueError(f"Expected 10 SUS answers, got {len(answers)}")
    total = 0
    for idx, raw in enumerate(answers, start=1):
        val = int(raw)
        if not (1 <= val <= 5):
            raise ValueError(f"Answer q{idx} must be in 1..5, got {val}")
        if idx % 2 == 1:
            total += val - 1
        else:
            total += 5 - val
    return total * 2.5


def evaluate_csv(csv_path: Path | str) -> dict[str, object]:
    """Reads SUS responses from a CSV file and computes summary statistics."""
    path = Path(csv_path)
    scores: list[float] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            answers = [int(row[f"q{i}"]) for i in range(1, 11)]
            scores.append(sus_score(answers))

    if not scores:
        return {"count": 0, "mean": 0.0, "min": 0.0, "max": 0.0, "scores": []}

    return {
        "count": len(scores),
        "mean": round(sum(scores) / len(scores), 2),
        "min": min(scores),
        "max": max(scores),
        "scores": scores,
    }


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("eval/sus_example.csv")
    result = evaluate_csv(target)
    print(f"File: {target}")
    print(f"Respondents: {result['count']}")
    print(f"Mean SUS: {result['mean']} (min={result['min']}, max={result['max']})")


if __name__ == "__main__":
    main()
