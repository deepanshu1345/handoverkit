"""Check the risk heuristic on a hand-worked ownership example."""

from handoverkit.risk.score import FileContext, leaver_risk


def test_sole_recent_owner_of_script_is_highest():
    shares = {"scripts/backup.sh": {"bob": 1.0}, "service.py": {"bob": 0.4, "alice": 0.6}}
    metadata = {
        "scripts/backup.sh": FileContext(has_docs=False, last_touched_by_leaver_days_ago=1),
        "service.py": FileContext(has_docs=True, last_touched_by_leaver_days_ago=100),
    }
    result = leaver_risk("bob", shares, metadata)
    assert result[0]["path"] == "scripts/backup.sh"
    assert result[0]["score"] == 100
    assert result[0]["bucket"] == "High"
    assert result[1]["score"] < result[0]["score"]
