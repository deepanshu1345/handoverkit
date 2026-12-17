"""Render an analysis result without calling external services."""

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

_TEMPLATES = Path(__file__).parent / "templates"
_ENV = Environment(
    loader=FileSystemLoader(_TEMPLATES),
    autoescape=select_autoescape(enabled_extensions=("html",), default_for_string=True),
    trim_blocks=True,
    lstrip_blocks=True,
)


def _view(report: dict) -> dict:
    """Validate the common report surface and sort risks deterministically."""
    for key in ("repo", "head_sha", "person", "truck_factor", "risks"):
        if key not in report:
            raise ValueError(f"Missing report field: {key}")
    risks = sorted(report["risks"], key=lambda item: (-item["score"], item["path"]))
    return {**report, "risks": risks}


def render_markdown(report: dict) -> str:
    """Produce a Markdown report and a checklist from an analysis dictionary."""
    return _ENV.get_template("report.md.j2").render(report=_view(report))


def render_html(report: dict) -> str:
    """Produce an autoescaped HTML report and a checklist."""
    return _ENV.get_template("report.html").render(report=_view(report))
