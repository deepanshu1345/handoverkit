"""Greedy truck factor, as in Avelino et al. 2016.

Frozen by collab/CONTRACTS.md. An author "covers" a file if their share is
at least 0.3, or they are the single highest-share author for it (so a file
split 0.28/0.27/0.25/0.2 among four people still has a top author covering
it, even though nobody clears the flat 0.3 bar). Repeatedly remove whichever
remaining author covers the most still-covered files; the truck factor is
how many removals it takes before more than half the files have nobody left
covering them.

Complexity is O(authors x files): each removal round rescans every file to
find its top remaining coverer, and there are at most `authors` rounds.
Kept fast with sets rather than reshuffling the whole structure in each
round.
"""

from __future__ import annotations

MIN_SHARE_TO_COVER = 0.3
UNCOVERED_FRACTION_LIMIT = 0.5


def _covering_authors(shares: dict[str, float]) -> set[str]:
    if not shares:
        return set()
    top_author = max(shares, key=lambda author: shares[author])
    return {author for author, share in shares.items() if share >= MIN_SHARE_TO_COVER} | {
        top_author
    }


def truck_factor(file_shares: dict[str, dict[str, float]]) -> int:
    """How many authors would have to leave before most files are orphaned.

    Greedy removal is a standard, documented approximation for this
    "minimum vertex set covering most of the graph" problem, not an exact
    optimum: removing the single biggest coverer each round can occasionally
    cost one extra removal versus trying every combination, but trying every
    combination is exponential and the difference is rarely more than one.
    """
    if not file_shares:
        return 0

    coverage = {path: _covering_authors(shares) for path, shares in file_shares.items()}
    total_files = len(coverage)
    uncovered_limit = total_files * UNCOVERED_FRACTION_LIMIT

    remaining = dict(coverage)
    removed = 0
    while True:
        uncovered = total_files - len(remaining)
        if uncovered > uncovered_limit:
            return removed
        if not remaining:
            return removed

        counts: dict[str, int] = {}
        for authors in remaining.values():
            for author in authors:
                counts[author] = counts.get(author, 0) + 1
        if not counts:
            return removed

        biggest = max(counts, key=lambda author: counts[author])
        removed += 1
        remaining = {
            path: authors - {biggest} for path, authors in remaining.items() if authors - {biggest}
        }


def truck_factor_by_directory(
    file_shares: dict[str, dict[str, float]], *, depth: int = 1
) -> dict[str, int]:
    """Truck factor per top-level directory (or `depth` levels deep).

    A file with no directory component (depth 0, at the repo root) is
    grouped under `"."`, matching how `git` itself denotes the root.
    """
    buckets: dict[str, dict[str, dict[str, float]]] = {}
    for path, shares in file_shares.items():
        parts = path.split("/")
        prefix = "/".join(parts[:depth]) if len(parts) > depth else "."
        buckets.setdefault(prefix, {})[path] = shares
    return {prefix: truck_factor(shares) for prefix, shares in buckets.items()}
