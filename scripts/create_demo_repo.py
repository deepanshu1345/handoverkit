#!/usr/bin/env python3
"""Create a small fictional Git repository for exploring handover reports."""

from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path


def git(repo: Path, *args: str, author: str | None = None) -> None:
    env = os.environ.copy()
    if author:
        env.update(
            {
                "GIT_AUTHOR_NAME": author,
                "GIT_AUTHOR_EMAIL": f"{author.lower()}@example.invalid",
                "GIT_COMMITTER_NAME": author,
                "GIT_COMMITTER_EMAIL": f"{author.lower()}@example.invalid",
            }
        )
    subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, env=env
    )


def create_demo_repo(path: Path) -> None:
    """Create the fixture only in a new or empty directory, never overwrite data."""
    if path.is_symlink():
        raise ValueError(f"Refusing to write through a symbolic link: {path}")
    path = path.resolve()
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise ValueError(f"Refusing to modify non-empty path: {path}")
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q")
    (path / "scripts").mkdir()
    (path / "scripts/backup.sh").write_text(
        "#!/bin/sh\necho 'synthetic backup'\n", encoding="utf-8"
    )
    git(path, "add", "scripts/backup.sh")
    git(path, "commit", "-qm", "Add backup script", author="Bob")
    (path / "service.py").write_text('def ping():\n    return "ok"\n', encoding="utf-8")
    git(path, "add", "service.py")
    git(path, "commit", "-qm", "Add service", author="Alice")
    (path / "service.py").write_text('def ping():\n    return "ready"\n', encoding="utf-8")
    git(path, "add", "service.py")
    git(path, "commit", "-qm", "Update service", author="Bob")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="new or empty directory for a synthetic Git repo")
    args = parser.parse_args()
    try:
        create_demo_repo(args.path)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Could not create demo repository: {exc}\n")
    print(f"Created a fictional repository at {args.path}. Try analyzing author Bob.")


if __name__ == "__main__":
    main()
