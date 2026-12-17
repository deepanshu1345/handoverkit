"""Classify a path as a risky file type: scripts, cron/CI, infra, migrations.

A team notices one of these is missing only when the job it runs stops
running, not when someone reads the code -- see spec section 6.4. A plain
path/extension check, deliberately simple for v1: it will miss a risky file
with an unusual name, and that limitation belongs in docs/architecture.md,
not hidden by a cleverer heuristic that just moves where it's wrong.
"""

from __future__ import annotations

import re

_RISKY_PATTERNS = (
    re.compile(r"\.(sh|bash|ps1)$"),
    re.compile(r"cron", re.IGNORECASE),
    re.compile(r"(^|/)\.github/workflows/"),
    re.compile(r"(^|/)\.gitlab-ci\.ya?ml$"),
    re.compile(r"(^|/)Jenkinsfile$"),
    re.compile(r"\.tf$"),
    re.compile(r"(^|/)Dockerfile"),
    re.compile(r"docker-compose"),
    re.compile(r"(^|/)migrations?/"),
    re.compile(r"(^|/)k8s/.*\.ya?ml$"),
)


def is_risky_file_type(path: str) -> bool:
    return any(pattern.search(path) for pattern in _RISKY_PATTERNS)
