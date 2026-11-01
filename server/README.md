# MathCDT server

Install the server dependency in the project virtual environment:

```powershell
python -m pip install -r server/requirements.txt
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
python -m unittest discover -s tests/integration -v
```

The suite refuses to reset any database not named `mathcdt_test`, then rebuilds
that database's `public` schema from the migration before testing it.

## Application factory and tutoring

`server.src.app.create_app(database_url, session_resolver)` registers the four
practice operations and three tutoring operations. The caller supplies a real
`VerifiedSessionResolver`; this factory does not implement login or bypass
session verification. Existing two-argument callers remain supported. Tests
can inject a deterministic provider through the keyword `tutor_provider`.

Tutoring routes are:

- `POST /practice/attempts/{attempt_id}/tutoring/exchanges`
- `GET /practice/attempts/{attempt_id}/tutoring/exchanges/{exchange_id}`
- `GET /practice/attempts/{attempt_id}/tutoring/exchanges`

Without injection, the factory uses the shared prompt and `gemini-2.5-flash`
adapter. Creating the app makes no model request and creates no SDK client.
Live generation reads `GEMINI_API_KEY` from the process environment; the factory
does not load `.env` itself. A missing/blank key returns 503 with
`provider_configuration` before reserving a new exchange. Ordinary practice,
saved tutor history, and saved request replay remain available without a key.
There is no automatic retry or model fallback.

Tutoring storage requires migrations 001 and 002, applied in order and only
once. On the dedicated test database, after migration 001:

```powershell
Get-Content server/migrations/002_create_tutoring_exchanges.sql -Raw |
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
python -m unittest tests.integration.test_tutoring_service tests.integration.test_tutoring_api -v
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
