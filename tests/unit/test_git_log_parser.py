"""The streaming git log parser: renames, binaries, merges, unusual names."""

from __future__ import annotations

import os
import subprocess

import pytest
from fixtures.builder import RepoBuilder, Write

from handoverkit.parsing.git_log import parse_log


def test_a_simple_add_is_attributed_to_its_author(tmp_path):
    repo = (
        RepoBuilder(tmp_path / "r")
        .commit("Bob", Write("a.py", "line1\nline2\n"), message="add a.py")
        .build()
    )

    commits = list(parse_log(repo))

    assert len(commits) == 1
    assert commits[0].author_name == "Bob"
    assert commits[0].files[0].path == "a.py"
    assert commits[0].files[0].added == 2
    assert commits[0].files[0].deleted == 0


def test_commits_come_out_oldest_first(tmp_path):
    repo = (
        RepoBuilder(tmp_path / "r")
        .commit("Bob", Write("a.py", "x\n"), message="first", days_ago=5)
        .commit("Asha", Write("b.py", "y\n"), message="second", days_ago=1)
        .build()
    )

    commits = list(parse_log(repo))

    assert [c.message for c in commits] == ["first", "second"]


def test_a_rename_carries_the_old_path(tmp_path):
    repo = (
        RepoBuilder(tmp_path / "r")
        .commit("Bob", Write("old.py", "x\n"), message="add")
        .commit("Bob", Write("new.py", old_path="old.py"), message="rename")
        .build()
    )

    commits = list(parse_log(repo))
    rename_commit = commits[1]

    assert len(rename_commit.files) == 1
    assert rename_commit.files[0].path == "new.py"
    assert rename_commit.files[0].old_path == "old.py"


def test_a_rename_with_a_shared_prefix_uses_brace_syntax(tmp_path):
    repo = (
        RepoBuilder(tmp_path / "r")
        .commit("Bob", Write("src/old.py", "x\n"), message="add")
        .commit("Bob", Write("src/new.py", old_path="src/old.py"), message="rename")
        .build()
    )

    commits = list(parse_log(repo))
    rename_commit = commits[1]

    assert rename_commit.files[0].path == "src/new.py"
    assert rename_commit.files[0].old_path == "src/old.py"


def test_a_binary_file_has_no_line_counts(tmp_path):
    repo_path = tmp_path / "r"
    repo = RepoBuilder(repo_path).build()
    binary = repo_path / "image.png"
    binary.write_bytes(b"\x89PNG\x00\x01\x02binary-not-text")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-q", "-m", "add binary"],
        cwd=repo,
        check=True,
        capture_output=True,
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "Bob",
            "GIT_AUTHOR_EMAIL": "bob@example.com",
            "GIT_COMMITTER_NAME": "Bob",
            "GIT_COMMITTER_EMAIL": "bob@example.com",
        },
    )

    commits = list(parse_log(repo))

    assert commits[0].files[0].added is None
    assert commits[0].files[0].deleted is None


def test_a_merge_commit_is_skipped_entirely(tmp_path):
    repo_path = tmp_path / "r"
    repo = (
        RepoBuilder(repo_path)
        .commit("Bob", Write("a.py", "x\n"), message="base", days_ago=2)
        .build()
    )
    subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=repo, check=True)
    (repo_path / "b.py").write_text("y\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-q", "-m", "feature work"],
        cwd=repo,
        check=True,
        capture_output=True,
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "Asha",
            "GIT_AUTHOR_EMAIL": "asha@example.com",
            "GIT_COMMITTER_NAME": "Asha",
            "GIT_COMMITTER_EMAIL": "asha@example.com",
        },
    )
    subprocess.run(["git", "checkout", "-q", "main"], cwd=repo, check=True)
    subprocess.run(
        ["git", "merge", "-q", "--no-ff", "-m", "merge feature", "feature"],
        cwd=repo,
        check=True,
        capture_output=True,
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "Bob",
            "GIT_AUTHOR_EMAIL": "bob@example.com",
            "GIT_COMMITTER_NAME": "Bob",
            "GIT_COMMITTER_EMAIL": "bob@example.com",
        },
    )

    commits = list(parse_log(repo))

    assert [c.message for c in commits] == ["base", "feature work"]
    assert all(not c.is_merge for c in commits)


def test_an_unusual_author_name_is_preserved_exactly(tmp_path):
    repo = (
        RepoBuilder(tmp_path / "r")
        .commit("José María O'Brien-López", Write("a.py", "x\n"), message="add")
        .build()
    )

    commits = list(parse_log(repo))

    assert commits[0].author_name == "José María O'Brien-López"


def test_an_empty_repo_yields_no_commits(tmp_path):
    repo = RepoBuilder(tmp_path / "r").build()

    assert list(parse_log(repo)) == []


def test_a_bad_repo_path_raises_instead_of_yielding_nothing_silently(tmp_path):
    with pytest.raises(RuntimeError):
        list(parse_log(tmp_path / "does-not-exist"))


def test_since_narrows_the_history(tmp_path):
    repo = (
        RepoBuilder(tmp_path / "r")
        .commit("Bob", Write("a.py", "x\n"), message="old", days_ago=400)
        .commit("Bob", Write("b.py", "y\n"), message="recent", days_ago=1)
        .build()
    )

    commits = list(parse_log(repo, since="30 days ago"))

    assert [c.message for c in commits] == ["recent"]


def test_a_unicode_filename_is_not_c_quoted(tmp_path):
    """Without core.quotePath=false, git renders this as "caf\\303\\251.py"."""
    repo = RepoBuilder(tmp_path / "r").commit("Bob", Write("café.py", "x\n"), message="add").build()

    commits = list(parse_log(repo))

    assert commits[0].files[0].path == "café.py"


def test_authored_at_is_timezone_aware_utc(tmp_path):
    repo = RepoBuilder(tmp_path / "r").commit("Bob", Write("a.py", "x\n")).build()

    commits = list(parse_log(repo))

    from datetime import UTC

    assert commits[0].authored_at.tzinfo == UTC
