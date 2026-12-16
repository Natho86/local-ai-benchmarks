"""Weighted scores with explicit coverage and independent evidence sources."""

from __future__ import annotations

from dataclasses import dataclass, field

WEIGHTS = {
    "functional": 30,
    "requirements": 20,
    "architecture": 15,
    "testing": 10,
    "security": 10,
    "autonomy": 10,
    "documentation": 5,
}


@dataclass
class CheckResult:
    id: str
    description: str
    requirement: str
    category: str
    source: str
    weight: float
    status: str
    seconds: float = 0
    diagnostic: str = ""
    reason: str = ""
    fraction: float = 0
    metrics: dict = field(default_factory=dict)


def score(results: list[CheckResult], overrides: dict[str, float]) -> dict:
    weights = {**WEIGHTS, **overrides}
    sources = {}
    for source in ("objective", "static", "manual", "judge"):
        categories = {}
        for category, weight in weights.items():
            checks = [
                check for check in results if check.category == category and check.source == source
            ]
            available = [check for check in checks if check.status != "unsupported"]
            planned = sum(check.weight for check in checks)
            measured = sum(check.weight for check in available)
            earned = sum(check.weight * check.fraction for check in available)
            categories[category] = {
                "score": 100 * earned / measured if measured else None,
                "coverage": measured / planned if planned else 0,
                "weight": weight,
            }
        measured_weight = sum(c["coverage"] * c["weight"] for c in categories.values())
        total_weight = sum(weights.values())
        points = sum((c["score"] or 0) * c["coverage"] * c["weight"] for c in categories.values())
        sources[source] = {
            "score": points / measured_weight if measured_weight else None,
            "coverage": measured_weight / total_weight,
            "categories": categories,
        }
    return sources
