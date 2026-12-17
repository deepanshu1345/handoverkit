"""Build tiny real git repos in a temp dir, one commit at a time.

Every test that needs known ownership goes through this, never a repo
cloned from the network: the point of a fixture is that the right answer is
known in advance because we wrote the history ourselves.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path


def _run(repo: Path, *args: str, env: dict[str, str] | None = None) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, env=env)


@dataclass
class Write:
    """One file write for a commit: create, modify, rename, or delete."""

    path: str
    content: str | None = None
    old_path: str | None = None
    delete: bool = False


@dataclass
class Commit:
    author_name: str
    author_email: str
    message: str
    writes: list[Write] = field(default_factory=list)
    days_ago: int = 0
    merge: bool = False


class RepoBuilder:
    """`RepoBuilder(tmp_path).commit(...).commit(...).build()` -> repo path."""

    def __init__(self, root: Path):
        self.root = root
        self._commits: list[Commit] = []

    def commit(
        self,
        author: str,
        *writes: Write,
        email: str | None = None,
        message: str = "change",
        days_ago: int = 0,
    ) -> RepoBuilder:
        self._commits.append(
            Commit(
                author_name=author,
                author_email=email or f"{author.lower().replace(' ', '.')}@example.com",
                message=message,
                writes=list(writes),
                days_ago=days_ago,
            )
        )
        return self

    def build(self) -> Path:
        self.root.mkdir(parents=True, exist_ok=True)
        _run(self.root, "init", "-q", "-b", "main")
        for commit in self._commits:
            self._apply(commit)
        return self.root

    def _apply(self, commit: Commit) -> None:
        for write in commit.writes:
            target = self.root / write.path
            if write.delete:
                target.unlink(missing_ok=True)
                continue
            if write.old_path:
                old = self.root / write.old_path
                old.rename(target) if old.exists() else None
            target.parent.mkdir(parents=True, exist_ok=True)
            if write.content is not None:
                target.write_text(write.content)

        when = (datetime.now(UTC) - timedelta(days=commit.days_ago)).isoformat()
        env = {
            "GIT_AUTHOR_NAME": commit.author_name,
            "GIT_AUTHOR_EMAIL": commit.author_email,
            "GIT_AUTHOR_DATE": when,
            "GIT_COMMITTER_NAME": commit.author_name,
            "GIT_COMMITTER_EMAIL": commit.author_email,
            "GIT_COMMITTER_DATE": when,
        }
        import os

        full_env = {**os.environ, **env}
        _run(self.root, "add", "-A")
        _run(self.root, "commit", "-q", "-m", commit.message, env=full_env)


def lines(*rows: str) -> str:
    """A short helper for building file content line by line in a test."""
    return "\n".join(rows) + "\n"


def repeat(line: str, n: int) -> str:
    """N distinct lines, so a diff actually shows n added lines, not one."""
    return "\n".join(f"{line} {i}" for i in range(n)) + "\n"


def make_repo(root: Path, commits: Iterable[Commit]) -> Path:
    builder = RepoBuilder(root)
    builder._commits = list(commits)
    return builder.build()
