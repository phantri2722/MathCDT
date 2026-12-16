# MathCDT server

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run this from the repository root. The backend requires Python 3.11 or newer.

```powershell
uv sync --locked
```

uv creates and manages `.venv` using [pyproject.toml](../pyproject.toml) and
[uv.lock](../uv.lock). Run backend commands from the repository root with
`uv run --locked`.

## HTTP API v1

The backend and the web proxy publish the current API under `/api/v1`. Existing
backend URLs such as `/auth/me` and proxy URLs such as `/api/auth/me` remain
available as compatibility aliases. Use `/api/v1` for new clients.

The [OpenAPI contract](../openapi.yaml) covers accounts, practice,
recommendations, and tutoring. A running backend serves Swagger UI at
`/docs` and the same contract as JSON at `/openapi.json`. The contract
describes FastAPI responses. The web proxy can also return its own origin,
request-size, and upstream errors.

After changing an API route or schema, regenerate the YAML from the repository
root. The export needs no database or Gemini credentials.

```powershell
uv run --locked python -m server.export_openapi
uv run --locked python -m server.export_openapi --check
```

## Local PostgreSQL

The project runs separate development and test databases with Docker Compose.
Only localhost can reach their ports. Development data uses a named volume;
test data is temporary and disappears when its container is removed.

Docker Desktop's WSL 2 engine requires the Windows **Virtual Machine Platform**
feature. If Docker reports that virtualization is unavailable, run this once
from PowerShell opened as Administrator, then restart Windows:

```powershell
dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
```

On first setup, create the ignored local configuration and replace both
passwords and their matching values inside the two connection URLs:

```powershell
Copy-Item .env.example .env
```

This workspace already has a local `.env`. Never commit that file.

Start both databases from the repository root:

```powershell
docker compose up -d
docker compose ps
```

The development database listens on `127.0.0.1:5432`; the test database uses
`127.0.0.1:5433`. Check them directly without installing `psql` on Windows:

```powershell
docker compose exec postgres-dev pg_isready -U mathcdt -d mathcdt_dev
docker compose exec postgres-test pg_isready -U mathcdt_test -d mathcdt_test
```

Stop the databases while keeping development data:

```powershell
docker compose down
```

Reset only the temporary test database:

```powershell
docker compose rm -sf postgres-test
docker compose up -d postgres-test
```

To delete development data as well, use `docker compose down -v`. This is a
destructive reset and should only be used when the local database can be lost.

## Database migrations

Migration 006 adds reviewed adaptation metadata. Migration 007 adds a nullable
practice check version so new checks can be ordered relative to published tutoring.
Migration 010 adds an explicit primary skill for multi-skill exercises. On a new
development database, apply the migrations and `server/seeds/dev_exercises.sql`,
then preview and apply the curriculum:

```powershell
uv run --locked python -m server.seed_adaptation_catalog
uv run --locked python -m server.seed_adaptation_catalog --apply
uv run --locked python -m evaluation.adaptation.audit_catalog
```

The importer reads `DATABASE_URL` from the environment or root `.env`.
Use `--skill` to restrict it to one or more primary skills. Reconcile audit
entries for missing or changed exercises before a full import into an existing
bank. The importer leaves mismatched exercise content untouched.

`ADAPTATION_RECOMMENDATIONS` accepts `baseline` (default), `targeted`, or
`profile`. `ADAPTATION_TUTORING` accepts `off` (default) or `on`. Apply
migrations through 010 before running the updated backend. In development, load
the reviewed fixture data and use `profile` to exercise all recommendation
rules and `on` to exercise the tutor projection and support suggestion. Run
`uv run --locked python -m evaluation.adaptation.replay` to compare the three
recommendation modes offline. Before enabling either capability for learners,
record the applicable review in DEC03 or the tutoring evaluation.

Migrations are ordered SQL files in `server/migrations`. Apply the initial
schema to an empty test database from the repository root:

```powershell
Get-Content server/migrations/001_create_practice_schema.sql -Raw |
    docker compose exec -T postgres-test psql -U mathcdt_test -d mathcdt_test -v ON_ERROR_STOP=1
```

Use the corresponding `postgres-dev`, `mathcdt`, and `mathcdt_dev` values only
when intentionally migrating the development database. A migration is applied
once; running this initial file again correctly fails because the tables exist.

Run the schema integration tests while `postgres-test` is healthy:

```powershell
uv run --locked python -m unittest discover -s tests/integration -v
```

The suite refuses to reset any database not named `mathcdt_test`, then rebuilds
that database's `public` schema from the migration before testing it.

## Application factory and tutoring

`server.src.app.create_app(database_url, secret_key)` registers accounts,
practice, tutoring, and recommendations with signed session verification.
The secret must contain at least 32 bytes. Tests can inject `session_resolver`,
a deterministic `tutor_provider`, and an `authoring_provider` into `create_app`.

Tutoring routes are:

- `POST /api/v1/practice/attempts/{attempt_id}/tutoring/exchanges`
- `GET /api/v1/practice/attempts/{attempt_id}/tutoring/exchanges/{exchange_id}`
- `GET /api/v1/practice/attempts/{attempt_id}/tutoring/exchanges`

Without injection, the factory uses the shared prompt and `gemini-2.5-flash`
adapter. Creating the app makes no model request and creates no SDK client.
Live generation reads `GEMINI_API_KEY` from the process environment; the factory
does not load `.env` itself. A missing/blank key returns 503 with
`provider_configuration` before reserving a new exchange. Ordinary practice,
saved tutor history, and saved request replay remain available without a key.
There is no automatic retry or model fallback.

AI-assisted exercise authoring (`POST /api/v1/exercises/ai-generate` and
`POST /api/v1/exercises/ai-classify`) also uses `GEMINI_API_KEY` and an
optional `GEMINI_AUTHORING_MODEL` override (defaulting to
`gemini-3.5-flash-lite`), returning `503` when `GEMINI_API_KEY` is missing while
manual authoring remains unaffected.

Tutoring storage requires migrations 001 and 002, applied in order and only
once. On the dedicated test database, after migration 001:

```powershell
Get-Content server/migrations/002_create_tutoring_exchanges.sql -Raw |
    docker compose exec -T postgres-test psql -U mathcdt_test -d mathcdt_test -v ON_ERROR_STOP=1
```

Roles and authorship require migration 004, applied after previous migrations:

```powershell
Get-Content server/migrations/004_add_roles_and_authorship.sql -Raw |
    docker compose exec -T postgres-test psql -U mathcdt_test -d mathcdt_test -v ON_ERROR_STOP=1
```

The integration suites apply missing tutoring migrations to `mathcdt_test`;
the application factory does not migrate a database automatically. No
development migration is implied by running tests or creating the app.

Tutor business/database errors use sanitized responses. All `/practice`
responses, including tutor validation/authentication errors, carry
`Cache-Control: no-store`. See the [tutoring contract](../docs/tutoring/implementation-contract.md)
for request bodies, replay status codes and history behavior. The wiring has
offline factory/router tests and PostgreSQL-backed HTTP workflow tests. Run the
tutor service/API suites without a Gemini key:

```powershell
uv run --locked python -m unittest tests.integration.test_tutoring_service tests.integration.test_tutoring_api -v
```

They use finite fake responses and event-controlled generation. The API suite
forbids live SDK access, applies missing migrations 001/002 only in `mathcdt_test`,
and cleans its own fixture rows. Shared fixtures live in
`tests/integration/tutoring_support.py`. Task 017 verification: 144 unit tests
pass; the last database regression (Task 016) passed 91 integration tests.
Live model quality review remains pending.

Task 017 prepares 29 evaluation cases / 34 turns, preserving the original set
and prompt. The runner supports original/fresh subsets, bounded repetitions,
same-attempt corrections and versioned reports with timing/token metadata.
See [evaluation preparation](../docs/tutoring/evaluation-preparation.md) for
offline preview and explicitly limited live commands. No live request is part
of automated tests; a completed run still requires human quality review.
## Run the development server

1. Reset note: a dev database created before migration 002 must be reset (`docker compose exec -T postgres-dev psql -U mathcdt -d mathcdt_dev -c "drop schema public cascade; create schema public;"`), which deletes dev data.
2. Apply every `server/migrations/*.sql` in filename order, then `server/seeds/dev_exercises.sql`, to `postgres-dev`.

In PowerShell:
```powershell
Get-ChildItem server/migrations/*.sql | Sort-Object Name | ForEach-Object {
    Get-Content $_.FullName -Raw | docker compose exec -T postgres-dev psql -U mathcdt -d mathcdt_dev -v ON_ERROR_STOP=1
}
Get-Content server/seeds/dev_exercises.sql -Raw |
    docker compose exec -T postgres-dev psql -U mathcdt -d mathcdt_dev -v ON_ERROR_STOP=1
```

In bash:
```bash
for f in server/migrations/*.sql server/seeds/dev_exercises.sql; do docker compose exec -T postgres-dev psql -U mathcdt -d mathcdt_dev -v ON_ERROR_STOP=1 < "$f"; done
```

Existing development databases also need `003_add_attempt_hiding_and_step_removal.sql` before starting the learner frontend.

3. `.env` needs `SECRET_KEY` (>= 32 bytes): `uv run --locked python -c "import secrets; print(secrets.token_hex(32))"`. Never commit it; rotating it logs everyone out and voids all links.
4. Start from the repo root with `uv run --locked uvicorn server.src.app.dev:app --host 127.0.0.1 --port 8000`. There is no dev login bypass.
5. Email is log-only: verification links and reset tokens appear in the server console on `email to=... subject=...` lines.

### Auth walkthrough (bash)

1. Register:
```bash
curl -i -X POST http://127.0.0.1:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"student@example.test","password":"password123"}'
```
Returns `202 Accepted`.

2. Open the verify link from the console:
```bash
curl -i "http://127.0.0.1:8000/api/v1/auth/verify?token=<token-from-console>"
```
Returns `200 OK`.

3. Log in:
```bash
curl -i -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"student@example.test","password":"password123"}'
```
Take `mathcdt_session` from `Set-Cookie` and `csrf_token` from the response body. The cookie is `Secure` and `HttpOnly`, so pass it manually with `-b "mathcdt_session=<value>"` and pass `-H "X-CSRF-Token: <csrf>"` on `POST` requests.

4. Inspect current session:
```bash
curl -i http://127.0.0.1:8000/api/v1/auth/me \
  -b "mathcdt_session=<value>"
```

5. Practice flow:
```bash
# Create attempt
curl -X POST http://127.0.0.1:8000/api/v1/attempts \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <csrf>" \
  -b "mathcdt_session=<value>" \
  -d '{"exercise_id":"1","client_attempt_key":"c0a80101-0000-0000-0000-000000000001"}'

# Submit step 1 (2x+6=10)
curl -X POST http://127.0.0.1:8000/api/v1/attempts/1/steps \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <csrf>" \
  -b "mathcdt_session=<value>" \
  -d '{"position":1,"equation_text":"2x+6=10","client_submission_key":"c0a80101-0000-0000-0000-000000000002","expected_state_version":"0"}'

# Submit step 2 (2x=4)
curl -X POST http://127.0.0.1:8000/api/v1/attempts/1/steps \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <csrf>" \
  -b "mathcdt_session=<value>" \
  -d '{"position":2,"equation_text":"2x=4","client_submission_key":"c0a80101-0000-0000-0000-000000000003","expected_state_version":"1"}'

# Submit step 3 (x=2)
curl -X POST http://127.0.0.1:8000/api/v1/attempts/1/steps \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <csrf>" \
  -b "mathcdt_session=<value>" \
  -d '{"position":3,"equation_text":"x=2","client_submission_key":"c0a80101-0000-0000-0000-000000000004","expected_state_version":"2"}'

# Fetch attempt: shows "completed": true
curl http://127.0.0.1:8000/api/v1/attempts/1 \
  -b "mathcdt_session=<value>"

# List exercises (needs server/seeds/dev_exercises.sql)
curl http://127.0.0.1:8000/api/v1/exercises \
  -b "mathcdt_session=<value>"

# List my attempts, most recently updated first
curl http://127.0.0.1:8000/api/v1/attempts \
  -b "mathcdt_session=<value>"
```
Each step requires a fresh `client_submission_key` UUID and the latest `state_version` from the previous response.

### Recommendation flow

Fetch a read-only suggestion with the verified session cookie:

```bash
curl http://127.0.0.1:8000/api/v1/recommendations \
  -b "mathcdt_session=<value>"
```

To start the suggested exercise, send its `exercise.id` to `POST /api/v1/attempts`
with a new browser-generated `client_attempt_key` UUID, the same session
cookie, and `X-CSRF-Token`:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/attempts \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <csrf>" \
  -b "mathcdt_session=<value>" \
  -d '{"exercise_id":"<suggested-id>","client_attempt_key":"c0a80101-0000-0000-0000-000000000010"}'
```

The recommendation does not create an attempt. After the POST succeeds, a
new GET skips that exercise for this account. Other exercises are available
through `GET /api/v1/exercises`.

6. Log out:
```bash
curl -i -X POST http://127.0.0.1:8000/api/v1/auth/logout \
  -H "X-CSRF-Token: <csrf>" \
  -b "mathcdt_session=<value>"
```
Returns `204 No Content`. The old cookie now gets `403 Forbidden`:
```bash
curl -i http://127.0.0.1:8000/api/v1/auth/me \
  -b "mathcdt_session=<value>"
```

7. Forgot password and reset:
```bash
# Request reset (returns 202 Accepted)
curl -i -X POST http://127.0.0.1:8000/api/v1/auth/forgot \
  -H "Content-Type: application/json" \
  -d '{"email":"student@example.test"}'

# Reset password with token from console (returns 204 No Content)
curl -i -X POST http://127.0.0.1:8000/api/v1/auth/reset \
  -H "Content-Type: application/json" \
  -d '{"token":"<token-from-console>","new_password":"newpassword1"}'
```

### Auth routes

| Route | Purpose |
| --- | --- |
| `POST /api/v1/auth/register` | Register an unverified account and send a verification link to email |
| `GET /api/v1/auth/verify` | Verify email address using token from verification link (idempotent; does not log in) |
| `POST /api/v1/auth/login` | Authenticate with email and password; issues `mathcdt_session` cookie and CSRF token |
| `GET /api/v1/auth/me` | Return current account ID, email, and CSRF token for the authenticated session |
| `POST /api/v1/auth/logout` | End session across all devices (increments `session_epoch`) and clear session cookie |
| `POST /api/v1/auth/forgot` | Request password reset instructions and token sent to email |
| `POST /api/v1/auth/reset` | Set new password with token; increments `session_epoch` and voids pending reset links |

Policy: `docs/project/Specifications.md`, section "DEC09 — v1 account-security profile".

## First admin

To grant the admin role to an existing account outside the application:

```sql
update accounts set role = 'admin', session_epoch = session_epoch + 1 where email = '<email>';
```

### Practice routes

All practice routes need a verified session cookie. `POST` and `DELETE` also need `X-CSRF-Token`.

| Route | Purpose |
| --- | --- |
| `GET /api/v1/exercises` | List reviewed, non-retired exercises with this account's `has_attempt` and `completed` |
| `POST /api/v1/attempts` | Start an attempt; resending the same `client_attempt_key` returns the same attempt |
| `GET /api/v1/attempts` | List this account's attempts, most recently updated first |
| `GET /api/v1/attempts/{attempt_id}` | Resume an attempt with its steps, checks, and current path |
| `POST /api/v1/attempts/{attempt_id}/steps` | Submit or revise a step (201); needs a fresh `client_submission_key`, the latest `expected_state_version`, and `equation_text` of at most 1024 characters |
| `POST /api/v1/attempts/{attempt_id}/steps/remove-last` | Remove the last active step and return the updated attempt |
| `DELETE /api/v1/attempts/{attempt_id}` | Hide an attempt from practice and history |

Interactive API docs: `http://127.0.0.1:8000/docs`.
