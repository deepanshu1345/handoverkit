"""Truck factor, checked against small hand-worked cases."""

from __future__ import annotations

from handoverkit.truckfactor.greedy import truck_factor, truck_factor_by_directory


def test_one_author_owning_everything_has_a_truck_factor_of_one():
    shares = {
        "a.py": {"bob": 1.0},
        "b.py": {"bob": 1.0},
        "c.py": {"bob": 1.0},
    }

    assert truck_factor(shares) == 1


def test_removing_bob_still_leaves_most_files_covered_by_asha():
    """4 files: bob covers 3, asha covers all 4. Removing bob alone orphans
    zero files (asha still covers everything), so the truck factor is 2."""
    shares = {
        "a.py": {"bob": 0.6, "asha": 0.4},
        "b.py": {"bob": 0.6, "asha": 0.4},
        "c.py": {"bob": 0.6, "asha": 0.4},
        "d.py": {"asha": 1.0},
    }

    assert truck_factor(shares) == 2


def test_a_sole_expert_on_one_file_among_many_still_counts():
    """9 files shared evenly by asha/carol, 1 file only dave touches.
    Removing asha then carol orphans 9/10 files (> 50%), so the factor is 2;
    dave's file alone is never enough to push past the 50% threshold."""
    shares = {f"shared_{i}.py": {"asha": 0.5, "carol": 0.5} for i in range(9)}
    shares["dave_only.py"] = {"dave": 1.0}

    assert truck_factor(shares) == 2


def test_no_files_gives_a_truck_factor_of_zero():
    assert truck_factor({}) == 0


def test_a_file_with_no_authors_is_simply_uncovered_from_the_start():
    shares = {"orphan.py": {}, "owned.py": {"bob": 1.0}}

    assert truck_factor(shares) == 1


def test_by_directory_scores_each_top_level_directory_independently():
    shares = {
        "frontend/app.js": {"bob": 1.0},
        "frontend/util.js": {"bob": 1.0},
        "backend/api.py": {"asha": 0.6, "carol": 0.4},
        "backend/db.py": {"asha": 0.6, "carol": 0.4},
    }

    result = truck_factor_by_directory(shares)

    assert result["frontend"] == 1
    assert result["backend"] == 2


def test_a_root_level_file_is_grouped_under_a_dot():
    shares = {"setup.py": {"bob": 1.0}}

    assert truck_factor_by_directory(shares) == {".": 1}


def test_a_near_tie_below_the_flat_share_bar_is_still_covered_by_its_top_author():
    """0.28/0.27/0.25/0.2 split: nobody clears 0.3, but the top author (0.28)
    still covers it, so a single removal orphans this one file."""
    shares = {"a.py": {"w": 0.28, "x": 0.27, "y": 0.25, "z": 0.2}}

    assert truck_factor(shares) == 1
