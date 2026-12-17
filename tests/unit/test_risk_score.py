"""Leaver risk score: weighted components, bucketing, and the spec's own
synthetic ground-truth case (section 8: the sole owner of a cron script)."""

from __future__ import annotations

import pytest

from handoverkit.risk.score import FileContext, bucket, leaver_risk


def test_bucket_boundaries():
    assert bucket(66.0) == "High"
    assert bucket(65.99) == "Medium"
    assert bucket(33.0) == "Medium"
    assert bucket(32.99) == "Low"
    assert bucket(0.0) == "Low"


def test_the_sole_owner_of_a_cron_script_ranks_first_and_high():
    """The spec's own synthetic ground truth (section 8): 'Bob is the only
    author of scripts/backup.sh' must rank High when Bob leaves."""
    shares = {
        "scripts/backup.sh": {"bob": 1.0},
        "src/app/views.py": {"bob": 0.3, "asha": 0.5, "carol": 0.2},
    }
    context = {
        "scripts/backup.sh": FileContext(has_docs=False, last_touched_by_leaver_days_ago=10),
        "src/app/views.py": FileContext(has_docs=True, last_touched_by_leaver_days_ago=200),
    }

    rows = leaver_risk("bob", shares, context)

    assert rows[0]["path"] == "scripts/backup.sh"
    assert rows[0]["bucket"] == "High"
    assert rows[0]["score"] == 100.0


def test_a_file_the_leaver_never_touched_is_excluded():
    shares = {"a.py": {"bob": 1.0}, "b.py": {"asha": 1.0}}

    rows = leaver_risk("bob", shares, {})

    assert [row["path"] for row in rows] == ["a.py"]


def test_more_other_experts_lowers_the_scarcity_component():
    shares_alone = {"a.py": {"bob": 0.5, "asha": 0.5}}
    shares_crowded = {"a.py": {"bob": 0.34, "asha": 0.33, "carol": 0.33}}

    alone = leaver_risk("bob", shares_alone, {})[0]
    crowded = leaver_risk("bob", shares_crowded, {})[0]

    assert alone["components"]["scarcity"] > crowded["components"]["scarcity"]
    assert alone["score"] > crowded["score"]


def test_an_expert_with_share_below_the_threshold_does_not_count_as_covering():
    shares = {"a.py": {"bob": 0.85, "asha": 0.05, "carol": 0.1}}

    rows = leaver_risk("bob", shares, {})

    assert rows[0]["components"]["scarcity"] == 0.5


def test_recency_is_zero_when_the_leaver_has_not_touched_it_in_90_days():
    shares = {"a.py": {"bob": 1.0}}
    recent = leaver_risk("bob", shares, {"a.py": FileContext(True, 10)})[0]
    stale = leaver_risk("bob", shares, {"a.py": FileContext(True, 400)})[0]

    assert recent["components"]["recency"] == 1.0
    assert stale["components"]["recency"] == 0.0
    assert recent["score"] > stale["score"]


def test_missing_context_defaults_to_the_least_alarming_assumptions():
    shares = {"a.py": {"bob": 1.0}}

    rows = leaver_risk("bob", shares, {})

    assert rows[0]["components"]["docs"] == 0.0
    assert rows[0]["components"]["recency"] == 0.0


def test_rows_are_sorted_highest_score_first_then_by_path():
    shares = {
        "low.py": {"bob": 0.2, "asha": 0.8},
        "high.py": {"bob": 1.0},
        "mid.py": {"bob": 0.5, "asha": 0.5},
    }

    rows = leaver_risk("bob", shares, {})

    assert [row["path"] for row in rows] == ["high.py", "mid.py", "low.py"]


def test_custom_weights_change_which_component_dominates():
    shares = {"a.py": {"bob": 1.0}}
    context = {"a.py": FileContext(has_docs=True, last_touched_by_leaver_days_ago=None)}
    share_only = {"share": 1.0, "scarcity": 0.0, "recency": 0.0, "file_type": 0.0, "docs": 0.0}

    rows = leaver_risk("bob", shares, context, weights=share_only)

    assert rows[0]["score"] == 100.0


def test_weights_must_name_exactly_the_five_components():
    with pytest.raises(ValueError):
        leaver_risk("bob", {"a.py": {"bob": 1.0}}, {}, weights={"share": 1.0})


def test_weights_must_sum_to_one():

    bad = {"share": 0.1, "scarcity": 0.1, "recency": 0.1, "file_type": 0.1, "docs": 0.1}
    with pytest.raises(ValueError):
        leaver_risk("bob", {"a.py": {"bob": 1.0}}, {}, weights=bad)


def test_weights_must_be_non_negative():

    bad = {"share": 1.1, "scarcity": -0.1, "recency": 0.0, "file_type": 0.0, "docs": 0.0}
    with pytest.raises(ValueError):
        leaver_risk("bob", {"a.py": {"bob": 1.0}}, {}, weights=bad)
