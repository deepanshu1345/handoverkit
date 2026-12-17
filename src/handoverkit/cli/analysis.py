"""Coordinate local Git history, author identities and handover estimates."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from handoverkit.knowledge.score import knowledge_scores
from handoverkit.parsing import parse_log
from handoverkit.risk.score import FileContext, leaver_risk
from handoverkit.truckfactor.greedy import truck_factor


def _canonical_identity(repo: Path, name: str, email: str) -> tuple[str, str]:
    result = subprocess.run(
        ["git", "-C", str(repo), "check-mailmap", f"{name} <{email}>"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(f"Could not resolve author identity: {result.stderr.strip()}")
    canonical = result.stdout.strip()
    if "<" not in canonical or not canonical.endswith(">"):
        raise RuntimeError("Git returned an invalid mailmap identity")
    canonical_name, canonical_email = canonical.rsplit("<", 1)
    return canonical_name.strip(), canonical_email[:-1].strip().casefold()


def resolve_authors(
    repo: Path, commits: list
) -> tuple[dict[tuple[str, str], str], dict[str, set[str]]]:
    """Use Git's explicit mailmap; never silently merge similar-looking people."""
    identities: dict[tuple[str, str], str] = {}
    names: dict[str, set[str]] = {}
    for commit in commits:
        key = (commit.author_name, commit.author_email)
        if key not in identities:
            name, email = _canonical_identity(repo, *key)
            identities[key] = email
            names.setdefault(name.casefold(), set()).add(email)
            names.setdefault(commit.author_name.casefold(), set()).add(email)
    return identities, names


def _final_path(path: str, renames: dict[str, str]) -> str:
    seen = set()
    while path in renames and path not in seen:
        seen.add(path)
        path = renames[path]
    return path


def analyze(repo: Path, person: str, tracked: set[str]) -> dict:
    commits = list(parse_log(repo))
    if not commits:
        raise ValueError("No commit history was found")
    identities, names = resolve_authors(repo, commits)
    query = person.strip().casefold()
    if not query:
        raise ValueError("Person must not be empty")
    candidates = {
        canonical
        for (_, raw_email), canonical in identities.items()
        if raw_email.casefold() == query
    }
    if query in identities.values():
        candidates.add(query)
    candidates.update(names.get(query, set()))
    if not candidates:
        raise ValueError(f"No author matches {person!r}; provide a Git author name or email")
    if len(candidates) != 1:
        raise ValueError(f"Name {person!r} is ambiguous; provide an email or configure .mailmap")
    author = next(iter(candidates))

    def author_of(commit):
        return identities[(commit.author_name, commit.author_email)]

    shares = {
        path: authors
        for path, authors in knowledge_scores(commits, author_of=author_of).items()
        if path in tracked
    }
    renames = {
        change.old_path: change.path
        for commit in commits
        for change in commit.files
        if change.old_path and change.old_path != change.path
    }
    last_seen = {}
    for commit in commits:
        if author_of(commit) != author:
            continue
        for change in commit.files:
            path = _final_path(change.path, renames)
            if path in tracked and (path not in last_seen or commit.authored_at > last_seen[path]):
                last_seen[path] = commit.authored_at
    now = datetime.now(UTC)
    metadata = {}
    for path in shares:
        age = max((now - last_seen[path]).total_seconds() / 86400, 0) if path in last_seen else None
        parent = repo / PurePosixPath(path).parent
        has_docs = any((parent / name).is_file() for name in ("README", "README.md", "readme.md"))
        metadata[path] = FileContext(has_docs=has_docs, last_touched_by_leaver_days_ago=age)
    head = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    )
    if head.returncode:
        raise RuntimeError(f"Could not read Git revision: {head.stderr.strip()}")
    return {
        "repo": str(repo),
        "head_sha": head.stdout.strip(),
        "person": person,
        "truck_factor": truck_factor(shares),
        "risks": leaver_risk(author, shares, metadata),
    }
