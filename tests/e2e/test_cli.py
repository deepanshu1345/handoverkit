"""Check the command line against a small real Git history."""

import importlib.util
from pathlib import Path

from typer.testing import CliRunner

from handoverkit.cli.main import app

spec = importlib.util.spec_from_file_location(
    "create_demo_repo", Path(__file__).resolve().parents[2] / "scripts/create_demo_repo.py"
)
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


def test_truck_factor_command_analyzes_real_history(tmp_path):
    repo = tmp_path / "repo"
    demo.create_demo_repo(repo)
    result = CliRunner().invoke(app, ["truck-factor", str(repo), "--by-dir"])
    assert result.exit_code == 0, result.output
    assert "Estimated truck factor:" in result.output
    assert "scripts:" in result.output
    assert "imperfect proxy" in result.output


def test_truck_factor_rejects_non_git_directory(tmp_path):
    result = CliRunner().invoke(app, ["truck-factor", str(tmp_path)])
    assert result.exit_code != 0
    assert "Cannot analyze repository" in result.output


def test_tracks_head_and_ignores_generated_files(tmp_path):
    import os
    import subprocess

    from handoverkit.cli.main import _current_files

    repo = tmp_path / "repo"
    demo.create_demo_repo(repo)
    (repo / "generated.lock").write_text("ignored", encoding="utf-8")
    (repo / "node_modules").mkdir()
    (repo / "node_modules/third_party.js").write_text("ignored", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(repo), "rm", "scripts/backup.sh"], check=True, capture_output=True
    )
    subprocess.run(["git", "-C", str(repo), "add", "generated.lock", "node_modules"], check=True)
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Alice",
        "GIT_AUTHOR_EMAIL": "a@example.invalid",
        "GIT_COMMITTER_NAME": "Alice",
        "GIT_COMMITTER_EMAIL": "a@example.invalid",
    }
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-qm", "Remove and add files"], check=True, env=env
    )
    assert _current_files(repo) == {"service.py"}


def test_analyze_generates_report_with_backup_as_high_risk(tmp_path):
    repo = tmp_path / "repo"
    demo.create_demo_repo(repo)
    report = tmp_path / "handover.md"
    result = CliRunner().invoke(
        app, ["analyze", str(repo), "--person", "Bob", "--output", str(report)]
    )
    assert result.exit_code == 0, result.output
    text = report.read_text(encoding="utf-8")
    assert "scripts/backup.sh" in text
    assert "| High |" in text
    assert "Walk through `scripts/backup.sh`" in text
    assert "Git authorship is only a proxy" in text
    second = CliRunner().invoke(
        app, ["analyze", str(repo), "--person", "Bob", "--output", str(report)]
    )
    assert second.exit_code != 0
    assert report.read_text(encoding="utf-8") == text


def test_analyze_rejects_missing_author(tmp_path):
    repo = tmp_path / "repo"
    demo.create_demo_repo(repo)
    result = CliRunner().invoke(app, ["analyze", str(repo), "--person", "Nobody"])
    assert result.exit_code != 0
    assert "No author matches" in result.output


def test_name_ambiguity_requires_email_or_explicit_mailmap(tmp_path):
    import os
    import subprocess

    repo = tmp_path / "repo"
    demo.create_demo_repo(repo)
    (repo / "other.py").write_text("other = True\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "other.py"], check=True)
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Bob",
        "GIT_AUTHOR_EMAIL": "other@example.invalid",
        "GIT_COMMITTER_NAME": "Bob",
        "GIT_COMMITTER_EMAIL": "other@example.invalid",
    }
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "Add other file"], check=True, env=env)
    before = CliRunner().invoke(app, ["truck-factor", str(repo)])
    assert "Estimated truck factor: 2" in before.output
    ambiguous = CliRunner().invoke(app, ["analyze", str(repo), "--person", "Bob"])
    assert ambiguous.exit_code != 0
    assert "ambiguous" in ambiguous.output
    (repo / ".mailmap").write_text(
        "Bob <bob@example.invalid> Bob <other@example.invalid>\n", encoding="utf-8"
    )
    after = CliRunner().invoke(app, ["truck-factor", str(repo)])
    assert "Estimated truck factor: 1" in after.output
    merged = CliRunner().invoke(app, ["analyze", str(repo), "--person", "Bob"])
    assert merged.exit_code == 0, merged.output
    assert "scripts/backup.sh" in merged.output and "other.py" in merged.output
    original_email = CliRunner().invoke(
        app, ["analyze", str(repo), "--person", "other@example.invalid"]
    )
    assert original_email.exit_code == 0, original_email.output
    assert "scripts/backup.sh" in original_email.output and "other.py" in original_email.output
