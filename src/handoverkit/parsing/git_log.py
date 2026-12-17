"""Stream `git log --numstat` into commit records, one line at a time.

Why streaming: a repo with 50k commits has a numstat output in the tens of
megabytes. Nothing here ever holds more than one commit's file changes in
memory at once, so parsing a huge repo costs time, not RAM.

Why `subprocess` and not GitPython: GitPython's commit walk still shells out
to `git`, then re-parses its output into a slower object layer. Going
straight to `git log --numstat` and parsing the text ourselves is simpler and
the stack's own choice (see docs/architecture.md).
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

_RECORD_SEP = "\x1e"
_FIELD_SEP = "\x1f"
_FORMAT = _RECORD_SEP + _FIELD_SEP.join(["%H", "%an", "%ae", "%aI", "%P", "%s"])


@dataclass(slots=True)
class FileChange:
    path: str
    old_path: str | None
    added: int | None
    deleted: int | None


@dataclass(slots=True)
class Commit:
    sha: str
    author_name: str
    author_email: str
    authored_at: datetime
    is_merge: bool
    message: str
    files: list[FileChange]


def _resolve_rename(raw_path: str) -> tuple[str, str | None]:
    """Turn numstat's rename spelling into (new_path, old_path).

    Git shows a full rename as `old/path.py => new/path.py` when the paths
    share no prefix, or `common/{old.py => new.py}` when they do. Anything
    without ` => ` or `{...}` is an ordinary, non-renamed path.
    """
    if "{" in raw_path and "=>" in raw_path:
        before, rest = raw_path.split("{", 1)
        inside, after = rest.split("}", 1)
        old_part, new_part = (p.strip() for p in inside.split("=>", 1))
        return f"{before}{new_part}{after}", f"{before}{old_part}{after}"
    if " => " in raw_path:
        old, new = (p.strip() for p in raw_path.split(" => ", 1))
        return new, old
    return raw_path, None


def _parse_numstat_line(line: str) -> FileChange:
    added_raw, deleted_raw, raw_path = line.split("\t", 2)
    path, old_path = _resolve_rename(raw_path)
    added = None if added_raw == "-" else int(added_raw)
    deleted = None if deleted_raw == "-" else int(deleted_raw)
    return FileChange(path=path, old_path=old_path, added=added, deleted=deleted)


def _parse_stream(stream: Iterator[str]) -> Iterator[Commit]:
    header: list[str] | None = None
    files: list[FileChange] = []

    def flush() -> Commit | None:
        if header is None:
            return None
        sha, name, email, iso_date, parents, message = header
        return Commit(
            sha=sha,
            author_name=name,
            author_email=email,
            authored_at=datetime.fromisoformat(iso_date).astimezone(UTC),
            is_merge=len(parents.split()) > 1,
            message=message,
            files=files,
        )

    for line in stream:
        line = line.rstrip("\n")
        if line.startswith(_RECORD_SEP):
            commit = flush()
            if commit is not None:
                yield commit
            header = line[1:].split(_FIELD_SEP)
            files = []
        elif line.strip():
            files.append(_parse_numstat_line(line))

    commit = flush()
    if commit is not None:
        yield commit


def parse_log(repo: Path, *, since: str | None = None) -> Iterator[Commit]:
    """Stream every non-merge commit's file changes, oldest first.

    Merge commits are skipped entirely: git's numstat for a merge is either
    empty or (with `-m`) one diff per parent, neither of which attributes
    lines to one author the way a normal commit does, and the spec's
    knowledge score has no defined meaning for a merge's changes.

    `core.quotePath=false` stops git from C-quoting non-ASCII path bytes, so
    the same file doesn't show up as two different strings depending on
    which commit touched it. A path containing a literal tab or newline is
    still a known, undocumented-no-further gap for v1.
    """
    args = [
        "git",
        "-c",
        "core.quotePath=false",
        "log",
        "--no-merges",
        "--find-renames",
        "--numstat",
        "--reverse",
        f"--format={_FORMAT}",
    ]
    if since:
        args.append(f"--since={since}")
    try:
        process = subprocess.Popen(
            args,
            cwd=repo,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
    except OSError as exc:
        raise RuntimeError(f"could not start git in {repo}: {exc}") from exc
    assert process.stdout is not None
    try:
        yield from _parse_stream(process.stdout)
    finally:
        process.stdout.close()
        return_code = process.wait()
        stderr = process.stderr.read() if process.stderr else ""
        if return_code != 0 and "does not have any commits yet" not in stderr:
            raise RuntimeError(f"git log failed ({return_code}): {stderr.strip()}")
