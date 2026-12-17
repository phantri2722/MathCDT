<h1 align="center">MathCDT</h1>

<p align="center">
  An adaptive mathematics practice system for Vietnamese students: step-by-step solution checking with STACK, contextual AI tutoring with Gemini, and follow-up practice driven by a learner model.
</p>

<p align="center">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white">
  <img alt="Next.js 16" src="https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white">
  <img alt="React 19" src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=111111">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white">
  <img alt="Tailwind CSS 4" src="https://img.shields.io/badge/Tailwind%20CSS-4-06B6D4?logo=tailwindcss&logoColor=white">
  <img alt="PostgreSQL 17" src="https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white">
  <img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white">
  <img alt="Gemini" src="https://img.shields.io/badge/Gemini-Tutor-8E75B2?logo=googlegemini&logoColor=white">
  <img alt="uv" src="https://img.shields.io/badge/uv-Python%20deps-DE5FE9">
</p>

<p align="center">
  <a href="#features">Features</a> •
  <a href="#tech-stack">Tech stack</a> •
  <a href="#quick-start">Quick start</a> •
  <a href="#configuration">Configuration</a> •
  <a href="#tests-and-evaluation">Tests</a> •
  <a href="#documentation">Docs</a>
</p>

## Features

| Area | What it does |
|---|---|
| Step-by-step practice | Students enter and revise solution steps (MathLive input, KaTeX rendering) and resume saved attempts. |
| Verified checking | STACK/Goemaxima checks each step over the reals for nine `problem_kind` values. `equation`, `evaluate`, `expand`, `factor` and `prime_factor` check every step as an equivalence chain. `derivative`, `integral`, `vector` and `set` check only the final answer. |
| Contextual tutoring | Gemini replies in Vietnamese using the selected step, saved checks and the student's own reasoning. Four help levels: concept, hint, one step, full solution. STACK verifies declared worked transformations before a reply is published. |
| Adaptive follow-up practice | The recommender runs in `baseline`, `targeted`, `profile`, `profile_continue` or `embedding` mode. The learner model (mastery, errors, strategy, performance, support) is derived on read from saved attempts. |
| Teacher tools | Author and publish exercises (including AI-assisted drafts with automatic STACK preview), assign exercises to students with notes and due dates, track completion and review attempts read-only. |
| Admin tools | Everything a Teacher can do, plus account views, Teacher role assignment and deletion of eligible accounts. |

> Adaptive recommendations and adaptive tutoring are off by default
> (`ADAPTATION_RECOMMENDATIONS=baseline`, `ADAPTATION_TUTORING=off`). Learner rollout
> awaits review. See [Adaptation](docs/project/Adaptation.md) and the
> [release scope](docs/project/Scope.md).

## Tech stack

| Layer | Stack |
|---|---|
| Backend | Python 3.11+, FastAPI, Pydantic, psycopg 3, uvicorn |
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS v4, Lucide |
| Math UI | MathLive (input), KaTeX (rendering) |
| Math checking | STACK REST API (`stackapi`) on Goemaxima (Maxima CAS) |
| AI | Google Gemini via `google-genai` (tutoring, exercise authoring, exercise embeddings) |
| Data | PostgreSQL 17 with ordered SQL migrations |
| Runtime | Docker Compose (PostgreSQL dev/test, STACK, Goemaxima) |
| Tooling | uv, npm, pytest, Playwright, OpenAPI (generated from FastAPI) |

### Architecture

```text
Browser ──► Next.js (UI + /api/v1 proxy) ──► FastAPI ──► PostgreSQL
                                               ├──► STACK REST API ──► Goemaxima
                                               └──► Gemini API
```

The browser only talks to the Next.js origin. The proxy forwards the HttpOnly
session cookie and CSRF token to the API. Full diagram:
[Architecture.mmd](docs/project/Architecture.mmd).

## Repository map

| Area | Path | Description |
|---|---|---|
| API server | `server/src/app/` | FastAPI application factory (`main.py`) and local entrypoint (`dev.py`) |
| Accounts | `server/src/modules/accounts/` | Registration, email verification, sessions, recovery, staff account operations |
| Practice | `server/src/modules/practice/` | Exercises, attempts, step revisions, path evaluation, AI authoring |
| Mathematics | `server/src/modules/mathematics/` | STACK adapter and verdict mapping |
| Tutoring | `server/src/modules/tutoring/` | Prompt, context building, Gemini provider, publication policy |
| Adaptation | `server/src/modules/adaptation/` | Learner model, error patterns, support policy |
| Recommendations | `server/src/modules/recommendations/` | Exercise selection modes and embeddings |
| Database | `server/migrations/`, `server/seeds/` | Ordered SQL migrations, development exercises, reviewed adaptation catalog |
| Web app | `web/src/` | `app/` routes, `features/` (accounts, exercises, practice, teacher), `shared/` |
| Evaluation | `evaluation/` | Checker, tutoring and adaptation evaluations |
| Integration tests | `tests/integration/` | PostgreSQL-backed tests |
| Docs | `docs/` | Scope, specifications, per-module design and review notes |
| API contract | `openapi.yaml` | Generated from the FastAPI app |

## Quick start

### Prerequisites

- [uv](https://docs.astral.sh/uv/getting-started/installation/) (manages Python 3.11+ and `.venv`)
- Node.js with npm
- Docker with Compose v2 (Docker Desktop, OrbStack or equivalent)
- A `GEMINI_API_KEY` for live tutoring and AI authoring. Without it, tutoring returns
  `503` and everything else works.

Commands are shown for macOS/Linux (bash) and Windows (PowerShell). Run them from the
repository root unless stated otherwise.

### 1. Install dependencies and create `.env`

<details open>
<summary>macOS / Linux</summary>

```bash
uv sync --locked
npm --prefix web ci
cp -n .env.example .env
uv run --locked python -c "import secrets; print(secrets.token_hex(32))"
```

</details>

<details>
<summary>Windows (PowerShell)</summary>

```powershell
uv sync --locked
npm.cmd --prefix web ci
if (!(Test-Path .env)) { Copy-Item .env.example .env }
uv run --locked python -c "import secrets; print(secrets.token_hex(32))"
```

</details>

In `.env`, set `SECRET_KEY` to the generated value, replace the PostgreSQL passwords and
use the same values in `DATABASE_URL` and `TEST_DATABASE_URL`. Add your `GEMINI_API_KEY`.
Never commit `.env`.

### 2. Start PostgreSQL and the STACK checker

Run this each time you start the app.

```bash
docker compose --profile stack up -d --wait postgres-dev stack
```

### 3. Apply migrations and seed data

On first setup, apply every migration, then the development exercises and the reviewed
adaptation catalog. On an existing database, apply only the pending migrations in order.
For example, if migrations through `009` are applied, apply `010_*.sql` onward.

<details open>
<summary>macOS / Linux</summary>

```bash
for f in server/migrations/*.sql; do
  docker compose exec -T postgres-dev psql -X -U mathcdt -d mathcdt_dev -v ON_ERROR_STOP=1 < "$f" || break
done
docker compose exec -T postgres-dev psql -X -U mathcdt -d mathcdt_dev -v ON_ERROR_STOP=1 < server/seeds/dev_exercises.sql
uv run --locked python -m server.seed_adaptation_catalog --apply
```

</details>

<details>
<summary>Windows (PowerShell)</summary>

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$migrationFiles = Get-ChildItem server/migrations/*.sql | Sort-Object Name
foreach ($file in $migrationFiles) {
    Get-Content -LiteralPath $file.FullName -Raw -Encoding utf8 |
        docker compose exec -T postgres-dev psql -X -U mathcdt -d mathcdt_dev -v ON_ERROR_STOP=1
    if ($LASTEXITCODE -ne 0) { throw "Migration failed: $($file.Name)" }
}

Get-Content -LiteralPath server/seeds/dev_exercises.sql -Raw -Encoding utf8 |
    docker compose exec -T postgres-dev psql -X -U mathcdt -d mathcdt_dev -v ON_ERROR_STOP=1
if ($LASTEXITCODE -ne 0) { throw "Exercise seed failed" }
uv run --locked python -m server.seed_adaptation_catalog --apply
if ($LASTEXITCODE -ne 0) { throw "Review the catalog import mismatch before continuing" }
```

</details>

Omit `--apply` to preview the catalog import. To find missing, untagged or changed
exercises, run `uv run --locked python -m evaluation.adaptation.audit_catalog`.

The database user, name and port in these commands match `.env.example`. If you changed
`POSTGRES_USER` or `POSTGRES_DB`, use your values.

### 4. Start the API

Keep this terminal open.

<details open>
<summary>macOS / Linux</summary>

```bash
MATHCDT_BASE_URL=http://localhost:3000 \
STACK_API_URL=http://127.0.0.1:3080/grade \
uv run --locked uvicorn server.src.app.dev:app --host 127.0.0.1 --port 8001
```

</details>

<details>
<summary>Windows (PowerShell)</summary>

```powershell
$env:MATHCDT_BASE_URL = 'http://localhost:3000'
$env:STACK_API_URL = 'http://127.0.0.1:3080/grade'
uv run --locked uvicorn server.src.app.dev:app --host 127.0.0.1 --port 8001
```

</details>

### 5. Start the web app

In a second terminal at the repository root:

<details open>
<summary>macOS / Linux</summary>

```bash
cd web
cp -n .env.example .env.local
MATHCDT_API_URL=http://127.0.0.1:8001 npm run dev -- --hostname 127.0.0.1 --port 3000
```

</details>

<details>
<summary>Windows (PowerShell)</summary>

```powershell
Set-Location web
$env:MATHCDT_API_URL = 'http://127.0.0.1:8001'
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

</details>

Repeat the `npm ci` command from step 1 when the lockfile changes.

### 6. Open the app

| App | URL |
|---|---|
| Web app | `http://localhost:3000` |
| Interactive API docs | `http://127.0.0.1:8001/docs` |
| STACK | `http://127.0.0.1:3080` |
| PostgreSQL (dev) | `127.0.0.1:5432` |

There are no default accounts. Register in the web app, then find the verification link
in the API terminal. MathCDT does not send email in development, and the same applies to
password-recovery codes. Do not share logs that contain these links or codes.

New accounts are Students. To create the first Admin, run this against the development
database, then sign in again:

```bash
docker compose exec -T postgres-dev psql -U mathcdt -d mathcdt_dev \
  -c "update accounts set role = 'admin', session_epoch = session_epoch + 1 where email = '<email>';"
```

Admins can then grant or remove the Teacher role with `PATCH /api/v1/accounts/{account_id}`.

### 7. Stop

Press `Ctrl+C` in both terminals, then from the repository root:

```bash
docker compose --profile stack stop postgres-dev stack maxima
```

PostgreSQL keeps accounts and practice history in the `postgres_dev_data` volume. Sign in
with the same credentials when you restart with that volume and the same `DATABASE_URL`.
`docker compose down -v` deletes that data.

## Configuration

Set these in `.env` (template: [.env.example](.env.example)). The frontend reads
`MATHCDT_API_URL` from `web/.env.local`.

| Variable | Purpose |
|---|---|
| `POSTGRES_*`, `POSTGRES_TEST_*` | Credentials, database names and ports for the Compose databases |
| `DATABASE_URL`, `TEST_DATABASE_URL` | Development and test connections. Must match the values above |
| `SECRET_KEY` | HMAC key for sessions, CSRF and email links. At least 32 bytes |
| `GEMINI_API_KEY` | Tutoring, AI authoring and embeddings |
| `GEMINI_AUTHORING_MODEL` | Optional. Default `gemini-3.5-flash-lite` |
| `GEMINI_EMBEDDING_MODEL` | Optional. Default `gemini-embedding-001` (256 dimensions) |
| `STACK_API_URL` | STACK endpoint. Without it, checks report `check_failed` |
| `STACK_MAX_CONCURRENCY` | Optional. Concurrent STACK requests |
| `MATHCDT_BASE_URL` | Frontend origin used in verification and recovery links (set in the API's environment) |
| `ADAPTATION_RECOMMENDATIONS` | `baseline` (default), `targeted`, `profile`, `profile_continue` or `embedding` |
| `ADAPTATION_TUTORING` | `off` (default) or `on` |
| `MATHCDT_API_URL` | Backend URL used by the Next.js server. Default in `web/.env.example` is `http://127.0.0.1:8001` |

Keep the same hostname (`localhost` or `127.0.0.1`) when signing in and practising. Use
port `8001` for the API unless you change both `--port` and `MATHCDT_API_URL`.

### Adaptation modes

| Mode | Behavior |
|---|---|
| `baseline` | First unattempted exercise in the configured order |
| `targeted` | Adds rules for recognized errors and follow-up after help |
| `profile` | Also uses mastery and recent performance for skill practice |
| `profile_continue` | Profile mode plus continue-practice rules |
| `embedding` | Same rules as `profile_continue`; when none applies, selects by exercise-embedding similarity before the ordered fallback |

`embedding` needs migration `012_add_exercise_embeddings.sql` and a backfill with a valid
`GEMINI_API_KEY`:

```bash
uv run --locked python -m server.backfill_exercise_embeddings --dry-run
uv run --locked python -m server.backfill_exercise_embeddings --prune
```

Compare the modes offline with `uv run --locked python -m evaluation.adaptation.replay`.

## API

The API is served under `/api/v1` and covers accounts, attempts, exercises, skills,
assignments, recommendations and tutoring. Contract: [openapi.yaml](openapi.yaml). A running
backend also serves Swagger UI at `/docs` and the JSON contract at `/openapi.json`.

After changing a route or schema, regenerate the contract. The export needs no database or
Gemini credentials.

```bash
uv run --locked python -m server.export_openapi
uv run --locked python -m server.export_openapi --check
```

## Tests and evaluation

```bash
# Backend unit tests
uv run --locked python -m pytest server

# Frontend type check
npm --prefix web run typecheck

# Backend integration tests (refuses any database not named mathcdt_test)
docker compose up -d postgres-test
uv run --locked python -m unittest discover -s tests/integration -v

# Frontend end-to-end tests (Playwright, runs `next start` on port 3100)
npm --prefix web run build && npm --prefix web test
```

See [web/README_TESTING.md](web/README_TESTING.md) for the tester guide and known
limitations.

Evaluation suites live in [evaluation/](evaluation/):

| Suite | Path | Needs |
|---|---|---|
| Checker benchmark and adversarial inputs | `evaluation/checker/` | STACK |
| Tutoring helpfulness, safety and problem resolution | `evaluation/tutoring/` | STACK and `GEMINI_API_KEY` |
| Recommendation replay, catalog audit and held-out evaluation | `evaluation/adaptation/` | Replay and audit need no live services |

## Documentation

| Topic | Link |
|---|---|
| Release scope | [docs/project/Scope.md](docs/project/Scope.md) |
| Product brief | [docs/project/Product_Brief.md](docs/project/Product_Brief.md) |
| Specifications | [docs/project/Specifications.md](docs/project/Specifications.md) |
| Architecture | [docs/project/Architecture.mmd](docs/project/Architecture.mmd) |
| Adaptation | [docs/project/Adaptation.md](docs/project/Adaptation.md) |
| Backend setup | [server/README.md](server/README.md) |
| Frontend setup | [web/README.md](web/README.md)              |
