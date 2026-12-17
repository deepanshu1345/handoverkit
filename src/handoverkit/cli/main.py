"""Command-line entry point for local Git history analysis."""

import subprocess
from pathlib import Path, PurePosixPath
from typing import Annotated

import typer

from handoverkit.cli.analysis import analyze, resolve_authors
from handoverkit.knowledge.score import knowledge_scores
from handoverkit.parsing import parse_log
from handoverkit.report import render_html, render_markdown
from handoverkit.truckfactor.greedy import truck_factor, truck_factor_by_directory

app = typer.Typer(no_args_is_help=True, help="Explore handover risk from a local Git repository.")


def _current_files(repo: Path) -> set[str]:
    """Analyze files in HEAD, excluding common generated and vendored paths."""
    result = subprocess.run(
        ["git", "-C", str(repo), "ls-tree", "-r", "-z", "--name-only", "HEAD"],
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip())
    paths = set()
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        path = raw.decode("utf-8", errors="surrogateescape")
        parts = PurePosixPath(path).parts
        if any(part in {"node_modules", "vendor", "dist", "build"} for part in parts):
            continue
        if path.endswith((".lock", ".min.js")):
            continue
        paths.add(path)
    return paths


@app.callback()
def main() -> None:
    """Analyze handover signals from a local repository."""


@app.command("truck-factor")
def truck_factor_command(
    repo: Annotated[Path, typer.Argument(exists=True, file_okay=False, resolve_path=True)],
    by_dir: Annotated[
        bool, typer.Option("--by-dir", help="Also show each top-level directory.")
    ] = False,
) -> None:
    """Estimate how many authors cover the majority of files."""
    try:
        tracked = _current_files(repo)
        commits = list(parse_log(repo))
        identities, _ = resolve_authors(repo, commits)
        shares = {
            path: authors
            for path, authors in knowledge_scores(
                commits,
                author_of=lambda commit: identities[(commit.author_name, commit.author_email)],
            ).items()
            if path in tracked
        }
    except (OSError, RuntimeError, ValueError) as exc:
        typer.echo(f"Cannot analyze repository: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Estimated truck factor: {truck_factor(shares)}")
    if by_dir:
        for directory, factor in sorted(truck_factor_by_directory(shares).items()):
            typer.echo(f"{directory}: {factor}")
    typer.echo("Git authorship is an imperfect proxy for knowledge.")


@app.command("analyze")
def analyze_command(
    repo: Annotated[Path, typer.Argument(exists=True, file_okay=False, resolve_path=True)],
    person: Annotated[str, typer.Option("--person", help="Exact author name or email.")],
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help="Create a new report file.")
    ] = None,
    format: Annotated[
        str, typer.Option("--format", help="Report format: markdown or html.")
    ] = "markdown",
) -> None:
    """Rank files for a named person's handover and generate a checklist."""
    if format not in {"markdown", "html"}:
        typer.echo("Format must be markdown or html.", err=True)
        raise typer.Exit(code=2)
    try:
        result = analyze(repo, person, _current_files(repo))
        report = render_markdown(result) if format == "markdown" else render_html(result)
        if output:
            with output.open("x", encoding="utf-8") as stream:
                stream.write(report)
            typer.echo(f"Created {output}")
        else:
            typer.echo(report)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.echo(f"Cannot create report: {exc}", err=True)
        raise typer.Exit(code=1) from exc


if __name__ == "__main__":
    app()
