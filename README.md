# Agentic AI Code Review & CI/CD Assistant

**Python · FastAPI · LangGraph · GitHub Actions · Docker · pytest**

A code-review service exposed as a REST API. Each review runs as a multi-step LangGraph agent workflow
that flags potential bugs, security problems and code-quality issues, and a GitHub Actions pipeline runs
the tests, reviews every pull request, and summarises the results.

## Architecture

```
POST /review ─► FastAPI ─► LangGraph workflow
                              ingest ─► static_analysis ─► [llm_review?] ─► aggregate ─► summarize
                                 └──── no .py files ────────────────────────────────────►┘
```

| Node | Job |
|---|---|
| `ingest` | Accepts a full file or a unified diff; extracts added lines with correct line numbers |
| `static_analysis` | 11 regex rules + AST rules (long functions, too many args, missing docstrings, syntax errors) |
| `llm_review` | *Optional* – LLM pass, runs only if `use_llm` and `ANTHROPIC_API_KEY` are set; failures degrade gracefully |
| `aggregate` | De-duplicates, filters by `min_severity`, sorts |
| `summarize` | Verdict (`approve` / `comment` / `request_changes`) + Markdown feedback |

Conditional edges: a diff with no Python changes skips straight to `summarize`; the LLM node is skipped if unavailable.

## Run locally

```bash
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload            # http://localhost:8000/docs
pytest                                   # 23 tests
python -m scripts.evaluate               # precision/recall on 5 labelled PRs
```

```bash
curl -X POST localhost:8000/review -H 'Content-Type: application/json' \
  -d '{"code": "try:\n    pass\nexcept:\n    pass\n"}'
```

Request fields: `code` **or** `diff` (exactly one), `filename`, `use_llm`, `min_severity` (`low|medium|high`).

## Docker

```bash
docker build -t code-review-assistant .
docker run -p 8000:8000 code-review-assistant
# or: docker compose up --build
```
Slim Python 3.11 image, non-root user, built-in `HEALTHCHECK`.

## CI/CD (`.github/workflows/ci.yml`)

| Job | What it does |
|---|---|
| `test` | Runs pytest → JUnit XML → Markdown **test summary** on the job page; runs the 5-PR evaluation |
| `review` (PRs only) | Diffs the PR, runs the agent, posts **review feedback** as a PR comment and job summary |
| `docker` | Builds the image, runs the container, smoke-tests `/health` and `/review` |

Optional: add an `ANTHROPIC_API_KEY` repo secret to enable the LLM review pass in CI.

## Tests (`tests/`)
- **API endpoints** – health, review of code/diff, 404/405
- **Error handling** – 422 for missing/both/blank/oversized/mistyped input, clean 500 on internal failure, syntax errors reported not crashed, LLM failure degrades gracefully
- **Output format** – exact response keys, enums, int line numbers, summary totals, workflow step order
- **Evaluation** – reviewer must keep ≥80% precision/recall on 5 labelled PRs (`eval/`)

## Evaluation
`eval/prs/` holds 5 hand-labelled PR diffs (error handling, eval/mutable defaults, secrets/shell, a clean
refactor, SQL injection). The rule-based reviewer scores 100% precision/recall on them. This is a small
set written alongside the rules, so treat it as a regression check rather than a general accuracy claim.
Add real PR diffs to `eval/prs/` and `eval/expected.json` to make it more meaningful.
