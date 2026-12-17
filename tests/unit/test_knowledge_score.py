"""The decayed knowledge score, checked against hand-worked numbers."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

from fixtures.builder import RepoBuilder, Write

from handoverkit.knowledge.score import contribution, first_authors, knowledge_scores
from handoverkit.parsing.git_log import parse_log


def test_contribution_is_the_square_root_of_lines_changed_with_no_decay_today():
    assert contribution(added=9, deleted=0, age_days=0) == math.sqrt(9)
    assert contribution(added=3, deleted=1, age_days=0) == math.sqrt(4)


def test_contribution_halves_every_180_days():
    fresh = contribution(added=16, deleted=0, age_days=0)
    one_half_life = contribution(added=16, deleted=0, age_days=180)
    two_half_lives = contribution(added=16, deleted=0, age_days=360)

    assert one_half_life == fresh / 2
    assert two_half_lives == fresh / 4


def test_a_sole_authors_share_is_exactly_one(tmp_path):
    repo = RepoBuilder(tmp_path / "r").commit("Bob", Write("a.py", "x\n" * 5)).build()
    commits = list(parse_log(repo))

    scores = knowledge_scores(commits, as_of=datetime.now(UTC))

    assert scores["a.py"] == {"bob@example.com": 1.0}


def test_two_authors_share_proportionally_to_their_decayed_contribution(tmp_path):
    now = datetime.now(UTC)
    repo = (
        RepoBuilder(tmp_path / "r")
        # Bob adds 9 lines today: contribution = sqrt(9) = 3, no decay.
        .commit("Bob", Write("a.py", "x\n" * 9), days_ago=0)
        # Asha adds 9 more lines 180 days ago: contribution = sqrt(9)*0.5 = 1.5.
        .commit("Asha", Write("a.py", "x\n" * 18), days_ago=180)
        .build()
    )
    commits = list(parse_log(repo))

    scores = knowledge_scores(commits, as_of=now)

    bob_contribution = math.sqrt(9)
    asha_contribution = math.sqrt(9) * 0.5
    total = bob_contribution + asha_contribution
    result = scores["a.py"]
    assert math.isclose(result["bob@example.com"], bob_contribution / total)
    assert math.isclose(result["asha@example.com"], asha_contribution / total)
    assert math.isclose(sum(result.values()), 1.0)


def test_history_before_a_rename_is_attributed_to_the_current_path(tmp_path):
    repo = (
        RepoBuilder(tmp_path / "r")
        .commit("Bob", Write("old.py", "x\n" * 4), days_ago=10)
        .commit("Asha", Write("new.py", old_path="old.py"), days_ago=5)
        .commit("Asha", Write("new.py", "x\n" * 4 + "y\n" * 4), days_ago=1)
        .build()
    )
    commits = list(parse_log(repo))

    scores = knowledge_scores(commits, as_of=datetime.now(UTC))

    assert "old.py" not in scores
    assert set(scores["new.py"]) == {"bob@example.com", "asha@example.com"}


def test_a_file_untouched_since_the_reference_time_has_no_decay_applied_twice():
    """age_days is computed once per commit, not accumulated across calls."""
    now = datetime.now(UTC)
    earlier = now - timedelta(days=90)
    assert contribution(4, 0, age_days=(now - earlier).total_seconds() / 86400) == contribution(
        4, 0, age_days=90
    )


def test_first_authors_credits_whoever_created_the_file(tmp_path):
    repo = (
        RepoBuilder(tmp_path / "r")
        .commit("Bob", Write("a.py", "x\n"), days_ago=10)
        .commit("Asha", Write("a.py", "x\ny\n"), days_ago=1)
        .build()
    )
    commits = list(parse_log(repo))

    creators = first_authors(commits)

    assert creators["a.py"] == "bob@example.com"


def test_first_authors_follows_a_rename_to_the_original_creator(tmp_path):
    repo = (
        RepoBuilder(tmp_path / "r")
        .commit("Bob", Write("old.py", "x\n"), days_ago=10)
        .commit("Asha", Write("new.py", old_path="old.py"), days_ago=1)
        .build()
    )
    commits = list(parse_log(repo))

    creators = first_authors(commits)

    assert creators["new.py"] == "bob@example.com"
    assert "old.py" not in creators


def test_author_of_can_collapse_aliases_into_one_identity(tmp_path):
    repo = (
        RepoBuilder(tmp_path / "r")
        .commit("Bob", Write("a.py", "x\n" * 4), email="bob@work.com", days_ago=0)
        .commit("Bob", Write("a.py", "x\n" * 8), email="bob@personal.com", days_ago=0)
        .build()
    )
    commits = list(parse_log(repo))

    scores = knowledge_scores(commits, author_of=lambda commit: "bob", as_of=datetime.now(UTC))

    assert scores["a.py"] == {"bob": 1.0}
