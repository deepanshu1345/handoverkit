"""Risk a leaving author's departure poses to each file they touched.

Weights from spec section 6.4, total 1.0 so the combined score lands in
0-100. Each component is its own 0-1 risk factor *before* weighting, so the
weights in `DEFAULT_WEIGHTS` are the only place "40% matters more than 10%"
is expressed — change them there, never by scaling a component's own formula.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from handoverkit.risk.file_types import is_risky_file_type

DEFAULT_WEIGHTS: Mapping[str, float] = {
    "share": 0.40,
    "scarcity": 0.25,
    "recency": 0.15,
    "file_type": 0.10,
    "docs": 0.10,
}

RECENCY_WINDOW_DAYS = 90
OTHER_EXPERT_SHARE_THRESHOLD = 0.1

HIGH_THRESHOLD = 66.0
MEDIUM_THRESHOLD = 33.0


@dataclass(frozen=True, slots=True)
class FileContext:
    """What the risk score needs about one file beyond its knowledge shares."""

    has_docs: bool
    last_touched_by_leaver_days_ago: float | None


def bucket(score: float) -> str:
    if score >= HIGH_THRESHOLD:
        return "High"
    if score >= MEDIUM_THRESHOLD:
        return "Medium"
    return "Low"


def _scarcity_factor(shares: Mapping[str, float], leaver: str) -> float:
    """Fewer other experts -> closer to 1.0. Zero others -> exactly 1.0."""
    other_experts = sum(
        1
        for author, share in shares.items()
        if author != leaver and share >= OTHER_EXPERT_SHARE_THRESHOLD
    )
    return 1.0 / (1.0 + other_experts)


def _recency_factor(days_ago: float | None) -> float:
    if days_ago is None:
        return 0.0
    return 1.0 if days_ago <= RECENCY_WINDOW_DAYS else 0.0


def _validate_weights(weights: Mapping[str, float]) -> None:
    if set(weights) != set(DEFAULT_WEIGHTS):
        raise ValueError(f"weights must have exactly the components {sorted(DEFAULT_WEIGHTS)}")
    if any(value < 0 for value in weights.values()):
        raise ValueError("weights must be non-negative")
    if abs(sum(weights.values()) - 1.0) > 1e-9:
        raise ValueError("weights must sum to 1.0")


def leaver_risk(
    leaver: str,
    file_shares: Mapping[str, Mapping[str, float]],
    file_context: Mapping[str, FileContext],
    *,
    weights: Mapping[str, float] = DEFAULT_WEIGHTS,
) -> list[dict]:
    """Every file the leaver has touched, scored and sorted highest-risk first.

    A file the leaver never touched (no entry, or a zero share) carries no
    risk from their departure and is left out entirely — the report should
    not list files unrelated to the person who's leaving.
    """
    _validate_weights(weights)
    rows: list[dict] = []
    for path, shares in file_shares.items():
        share = shares.get(leaver, 0.0)
        if share <= 0.0:
            continue
        context = file_context.get(
            path, FileContext(has_docs=True, last_touched_by_leaver_days_ago=None)
        )

        components = {
            "share": share,
            "scarcity": _scarcity_factor(shares, leaver),
            "recency": _recency_factor(context.last_touched_by_leaver_days_ago),
            "file_type": 1.0 if is_risky_file_type(path) else 0.0,
            "docs": 0.0 if context.has_docs else 1.0,
        }
        score = sum(components[name] * weight for name, weight in weights.items()) * 100.0

        rows.append(
            {
                "path": path,
                "score": round(score, 2),
                "bucket": bucket(score),
                "components": components,
            }
        )

    rows.sort(key=lambda row: (-row["score"], row["path"]))
    return rows
