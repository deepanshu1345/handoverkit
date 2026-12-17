"""Per-file, per-author knowledge share, decayed by age.

Frozen by collab/CONTRACTS.md:

    contribution(added, deleted, age_days) = sqrt(added + deleted) * 0.5 ** (age_days / 180)
    share(author, file) = sum(contribution) for author / sum(contribution) for all authors on file

A square root on lines changed so one 2,000-line auto-formatting commit
doesn't outweigh two years of steady, careful ownership; a 180-day half-life
so knowledge from last month counts far more than knowledge from three years
ago, the way a person's own memory of a file actually fades.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import UTC, datetime

from handoverkit.parsing.git_log import Commit

HALF_LIFE_DAYS = 180.0


def contribution(added: int, deleted: int, age_days: float) -> float:
    lines = max(added, 0) + max(deleted, 0)
    decay = 0.5 ** (age_days / HALF_LIFE_DAYS)
    return math.sqrt(lines) * decay


def _resolve_final_path(renames: dict[str, str], path: str) -> str:
    """Follow a chain of renames to where a file ended up, or stayed if none."""
    seen: set[str] = set()
    current = path
    while current in renames and current not in seen:
        seen.add(current)
        current = renames[current]
    return current


def knowledge_scores(
    commits: Iterable[Commit],
    *,
    author_of: callable = lambda commit: commit.author_email,
    as_of: datetime | None = None,
) -> dict[str, dict[str, float]]:
    """Every file's authors and their decayed, normalised share of it.

    `author_of` maps a commit to the author identity to credit; pass the
    alias-merge lookup here to collapse someone's several emails into one id.
    Contributions are summed by the path a file had *at the time of the
    commit*, then every path is resolved forward through any later renames
    so history is attributed to where the file lives now, matching how a
    person reading `git log --follow` on today's path would see it.
    """
    as_of = as_of or datetime.now(UTC)
    renames: dict[str, str] = {}
    raw_totals: dict[str, dict[str, float]] = {}

    for commit in commits:
        author = author_of(commit)
        age_days = max((as_of - commit.authored_at).total_seconds() / 86400, 0.0)
        for change in commit.files:
            if change.old_path and change.old_path != change.path:
                renames[change.old_path] = change.path
            weight = contribution(change.added or 0, change.deleted or 0, age_days)
            bucket = raw_totals.setdefault(change.path, {})
            bucket[author] = bucket.get(author, 0.0) + weight

    merged: dict[str, dict[str, float]] = {}
    for raw_path, authors in raw_totals.items():
        final_path = _resolve_final_path(renames, raw_path)
        target = merged.setdefault(final_path, {})
        for author, weight in authors.items():
            target[author] = target.get(author, 0.0) + weight

    return {
        path: {author: weight / total for author, weight in authors.items()}
        for path, authors in merged.items()
        if (total := sum(authors.values()))
    }


def first_authors(
    commits: Iterable[Commit],
    *,
    author_of: callable = lambda commit: commit.author_email,
) -> dict[str, str]:
    """Who created each file (by its current path, after renames).

    Separate from `knowledge_scores` because degree-of-authorship research
    treats "created this file" as its own signal, not just an input folded
    into the decayed share -- see spec section 6.2.
    """
    renames: dict[str, str] = {}
    first_seen: dict[str, datetime] = {}
    first_author: dict[str, str] = {}

    for commit in commits:
        author = author_of(commit)
        for change in commit.files:
            if change.old_path and change.old_path != change.path:
                renames[change.old_path] = change.path
            if change.path not in first_seen or commit.authored_at < first_seen[change.path]:
                first_seen[change.path] = commit.authored_at
                first_author[change.path] = author

    result: dict[str, str] = {}
    seen_at: dict[str, datetime] = {}
    for raw_path, when in first_seen.items():
        final_path = _resolve_final_path(renames, raw_path)
        if final_path not in seen_at or when < seen_at[final_path]:
            seen_at[final_path] = when
            result[final_path] = first_author[raw_path]
    return result
