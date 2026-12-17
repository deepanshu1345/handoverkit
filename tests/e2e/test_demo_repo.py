import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "create_demo_repo", Path(__file__).resolve().parents[2] / "scripts" / "create_demo_repo.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class DemoRepoTests(unittest.TestCase):
    def test_demo_has_real_commits_and_sole_owner_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            module.create_demo_repo(root)
            authors = subprocess.check_output(
                ["git", "-C", str(root), "log", "--format=%an", "--", "scripts/backup.sh"],
                text=True,
            ).splitlines()
            self.assertEqual(authors, ["Bob"])
            count = subprocess.check_output(
                ["git", "-C", str(root), "rev-list", "--count", "HEAD"], text=True
            ).strip()
            self.assertEqual(count, "3")

    def test_never_overwrites_an_existing_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "important").write_text("keep", encoding="utf-8")
            with self.assertRaises(ValueError):
                module.create_demo_repo(root)
            self.assertEqual((root / "important").read_text(), "keep")


def test_parser_reads_the_demo_ownership_history(tmp_path):
    from handoverkit.parsing import parse_log

    root = tmp_path / "demo"
    module.create_demo_repo(root)
    commits = list(parse_log(root))
    assert len(commits) == 3
    backup = [
        commit for commit in commits if any(f.path == "scripts/backup.sh" for f in commit.files)
    ]
    assert [commit.author_name for commit in backup] == ["Bob"]


def test_demo_rejects_symbolic_link(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    link.symlink_to(target, target_is_directory=True)
    with pytest.raises(ValueError):
        module.create_demo_repo(link)
    assert list(target.iterdir()) == []
