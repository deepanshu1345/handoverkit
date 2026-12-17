"""The risky-file-type classifier, checked against the spec's own examples."""

from __future__ import annotations

from handoverkit.risk.file_types import is_risky_file_type


def test_scripts_cron_ci_infra_and_migrations_are_risky_file_types():
    assert is_risky_file_type("scripts/backup.sh")
    assert is_risky_file_type("deploy/nightly_cron_job.py")
    assert is_risky_file_type(".github/workflows/ci.yml")
    assert is_risky_file_type("infra/main.tf")
    assert is_risky_file_type("Dockerfile")
    assert is_risky_file_type("docker-compose.yml")
    assert is_risky_file_type("db/migrations/0001_init.py")
    assert is_risky_file_type("k8s/deployment.yaml")
    assert is_risky_file_type(".gitlab-ci.yml")
    assert is_risky_file_type("ops/Jenkinsfile")


def test_an_ordinary_module_is_not_a_risky_file_type():
    assert not is_risky_file_type("src/app/views.py")
    assert not is_risky_file_type("README.md")
