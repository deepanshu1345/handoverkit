# HandoverKit

Target role: SDE 1 / Software Engineer I
One line: point it at a repository and an engineer who is leaving, and it finds the code, scripts and reviews that only that person understands, then produces a risk report and a handover checklist for their manager.

## 1. Problem

Engineers in India usually serve 30-90 day notice periods, but handovers are a rushed document written from memory. Weeks later the team discovers a cron script, a config file or a whole module that only the person who left ever touched. HandoverKit finds those risks from git history before the last day, while there's still time to transfer knowledge.

It also gives a team-wide view: the "truck factor", meaning how many people would have to leave before parts of the codebase have no one who knows them.

## 2. Scope of version 1

In scope:
- A CLI (`handover analyze <repo> --person "Name"`) and a small FastAPI service with the same features.
- Parse git history fast, with rename tracking and author aliases (same person, different emails).
- Per-file knowledge scores per author, with time decay.
- Files where the leaving person is the main or only expert.
- Truck factor for the repo and per top-level directory.
- Risky file types: scripts, cron/CI files, infra configs, migrations.
- Optional: unreviewed pull requests and open PRs from the GitHub API.
- A Markdown and HTML report with a prioritised handover checklist.
- An optional LLM summary of each high-risk file ("what this does, what to ask before they leave"). It's off by default and the report works without it.

Out of scope: non-git version control, a full web UI.

## 3. Stack (decided)

| Part | Choice |
|------|--------|
| Language | Python 3.12 |
| Git parsing | `git log --numstat --follow`-style parsing via `subprocess` (faster than GitPython on big repos), streaming line by line |
| CLI | Typer + Rich (tables, progress bar) |
| API | FastAPI (`POST /analyze`, `GET /reports/{id}`) |
| Storage | SQLite via SQLAlchemy (a local tool: no server database needed). Caches parsed history keyed by repo + HEAD sha |
| Reports | Jinja2 templates for Markdown and HTML |
| GitHub data | `httpx` against the GitHub REST API (optional token) |
| LLM | Optional, same `llm` module as other projects; FakeLLM in tests |
| Tests | pytest with tiny git repos created in temp dirs by a fixture builder |

## 4. Architecture

```mermaid
flowchart LR
  R[Git repo] --> P[History parser]
  P --> C[(SQLite cache: commits, file changes, aliases)]
  C --> K[Knowledge model per file and author]
  K --> S[Leaver risk scorer]
  K --> T[Truck factor greedy algorithm]
  GH[GitHub API optional] --> S
  S --> REP[Report: Markdown / HTML + checklist]
  T --> REP
  LLM[LLM summary optional] --> REP
```

## 5. Data model

- `commits(sha, author_id, authored_at, message, is_merge)`
- `file_changes(sha, path, old_path, added, deleted)`
- `authors(id, canonical_name)` and `author_emails(email, author_id)`, built from `.mailmap` plus a name/email-local-part similarity merge (needs a confirm step)
- `file_knowledge(path, author_id, score)`, computed
- `reports(id, repo, head_sha, person, created_at, json)`

## 6. Core logic

### 6.1 Parsing
- `git log --no-merges --numstat --format=<custom delimiter>` streamed. Handle renames (`{old => new}` syntax) so history follows the file.
- Ignore vendored, generated and lock files using a default ignore list (`*.lock`, `node_modules/`, `dist/`, `*.min.js`, migrations are kept but tagged).

### 6.2 Knowledge score (per file, per author)
For every change to a file by an author:
`contribution = (added + deleted) ^ 0.5 * decay`, where `decay = 0.5 ^ (age_days / 180)` (half-life of 6 months).
Square root so one giant commit doesn't outweigh steady ownership. Authorship share = author's contribution / total for the file.
Also count "first author" (created the file), which research on degree-of-authorship shows matters.

### 6.3 Truck factor (greedy, as in Avelino et al. 2016)
1. A file is "covered" by an author if their share ≥ 0.3 or they are the top author.
2. Repeatedly remove the author who covers the most files.
3. Stop when more than 50% of files have no covering author left.
4. The truck factor is the number of authors removed.

Compute it for the whole repo and each top-level directory. Complexity is roughly O(A × F); document it and keep it fast with sets.

### 6.4 Leaver risk score (per file)
Score from 0 to 100, combining:
- the leaver's authorship share (40%)
- number of other people with a share ≥ 0.1 (fewer means riskier) (25%)
- recency: the leaver touched it in the last 90 days (15%)
- file type weight: scripts, cron, CI, infra and migrations count more (10%)
- no docs: no README in the folder, no docstrings/comments ratio below a threshold (10%)

Weights live in a config file and are explained in the README. Output the files sorted by score, grouped into High, Medium and Low.

### 6.5 Checklist generator
For each High file: "Walk through X with a teammate", "Document how Y is run and when", "Add a second reviewer for Z". Plus open PRs to finish or hand over, and recurring jobs found in CI/cron files.

## 7. CLI and API

```
handover analyze ./repo --person "Asha Rao" --since 2y --github owner/repo --format html
handover truck-factor ./repo --by-dir
handover aliases ./repo        # show and confirm merged identities
```
API: `POST /analyze` with `{repo_path or git_url, person}`, `GET /reports/{id}`, `GET /reports/{id}.html`.

## 8. Evaluation

- Run it on 3 well-known open-source repos (for example `psf/requests`, `pallets/flask`, `encode/httpx`). For each, report the truck factor, analysis time, and number of commits processed. Where published truck-factor numbers exist for a repo, compare with them and explain any difference.
- Synthetic ground truth: a fixture builder creates repos with known ownership (e.g. "Bob is the only author of `scripts/backup.sh`"). Tests assert Bob's file ranks High.
- Performance: time to analyse a repo with [N] commits; the cache makes the second run fast.

All results go to `docs/results.md`. Use only public repos, and in public results show names exactly as they appear in public git history, or anonymised.

## 9. Tests

- Parser: renames, binary files (`-` in numstat), merge commits skipped, unusual author names.
- Alias merge from `.mailmap`.
- Knowledge score: decay and square-root behaviour on hand-made histories.
- Truck factor: small hand-worked repos with known answers.
- Risk ranking: the synthetic "sole owner of a cron script" case ranks first.
- CLI: `analyze` produces a report file; the API returns the same JSON.

## 10. One-day build plan

| Hours | Work |
|-------|------|
| 0-1 | Repo, Typer CLI skeleton, fixture builder for test repos, CI |
| 1-2.5 | Streaming git log parser with renames, SQLite cache, tests |
| 2.5-3.5 | Aliases from .mailmap + similarity suggestions |
| 3.5-4.5 | Knowledge score with decay, tests |
| 4.5-5.5 | Truck factor greedy algorithm, tests on hand-worked repos |
| 5.5-6.5 | Leaver risk score + checklist |
| 6.5-7.5 | Markdown/HTML report with Jinja2 |
| 7.5-8.5 | FastAPI endpoints, optional GitHub PR data |
| 8.5-10 | Run on 3 open-source repos, results.md, README |

## 11. Resume bullets (fill in only measured numbers)

- Built HandoverKit, a Python CLI and API that reads git history to find code only one engineer understands, and produces a risk report and handover checklist before someone leaves.
- Implemented a time-decayed authorship model and a greedy truck-factor algorithm, analysing [measured N] commits of an open-source repo in [measured T] seconds.
- Tested ownership detection on generated repositories with known owners, and parsed renames and author aliases correctly.

## 12. Interview prep

1. Why a square root on lines changed, and why a 6-month half-life?
2. Walk through the truck-factor algorithm. What's its complexity? Is greedy optimal?
3. How do you handle renamed files and people with several emails?
4. Why stream `git log` instead of loading everything into memory?
5. Why SQLite here and Postgres elsewhere?
6. What are the limits of using git history as a proxy for knowledge? (Pairing, reviews, design work don't show up.)
7. What are the privacy concerns of a tool like this, and how would you address them?

## 13. Stretch goals

- GitHub Action that comments the truck factor on PRs touching low-coverage areas.
- Review-graph analysis: who reviews whose code.
- Export the checklist to Jira or GitHub issues.
