# HandoverKit

HandoverKit helps a team plan a handover by ranking files associated with a departing author and generating a checklist. Its estimates come from Git history; they do not measure a person's actual knowledge and omit reviews, pairing and design work.

## Run locally

Requirements: Git, Python 3.12 and `uv`. The default workflow needs no network access or API key.

```sh
uv sync --extra dev
uv run python scripts/create_demo_repo.py /tmp/handoverkit-demo
uv run handover analyze /tmp/handoverkit-demo --person Bob --output handover.md
uv run handover truck-factor /tmp/handoverkit-demo --by-dir
```

Choose a new or empty path for the synthetic demo repository. `analyze` also accepts a local repository and an exact Git author email. It writes Markdown to stdout unless `--output` is supplied; it refuses to overwrite an existing output file. Use `--format html` for an HTML report. An ambiguous author name is rejected; use an email or configure the repository's `.mailmap` to resolve aliases.

## How scores work

Changes are weighted by the square root of lines added and deleted and decay with a 180-day half-life. Risk combines authorship share (40%), scarcity of other contributors (25%), recent activity (15%), critical file type (10%), and missing nearby README (10%). These are heuristics for prioritizing a conversation, not factual estimates of what someone knows. Truck factor is a greedy approximation based on authorship share.

The tool reads Git history and can include names and email addresses in local processing. Review the output before sharing it. It excludes deleted files and common generated/vendor directories from its final report. Complex Git path quoting and rename histories, binary files with no line counts, people who contribute through shared accounts, and undocumented knowledge transfer can affect accuracy.

## Checks and scope

```sh
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

This bounded v1 covers offline CLI analysis and Markdown/HTML reports. API access, SQLite caching, GitHub integration, LLM summaries and large-repository benchmarking are outside the v1 boundary. No performance or adoption numbers have been claimed. See [architecture](docs/architecture.md) and [v1 scope](docs/v1.md).

## License

MIT
