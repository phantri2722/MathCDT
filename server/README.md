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

3. `.env` needs `SECRET_KEY` (>= 32 bytes): `python -c "import secrets; print(secrets.token_hex(32))"`. Never commit it; rotating it logs everyone out and voids all links.
4. Start from the repo root (Python >= 3.10): `python -m uvicorn server.src.app.dev:app --host 127.0.0.1 --port 8000`. There is no dev login bypass.
5. Email is log-only: verification links and reset tokens appear in the server console on `email to=... subject=...` lines.

### Auth walkthrough (bash)

1. Register:
```bash
curl -i -X POST http://127.0.0.1:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"student@example.test","password":"password123"}'
```
Returns `202 Accepted`.

2. Open the verify link from the console:
```bash
curl -i "http://127.0.0.1:8000/auth/verify?token=<token-from-console>"
```
Returns `200 OK`.

3. Log in:
```bash
curl -i -X POST http://127.0.0.1:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"student@example.test","password":"password123"}'
```
Take `mathcdt_session` from `Set-Cookie` and `csrf_token` from the response body. The cookie is `Secure` and `HttpOnly`, so pass it manually with `-b "mathcdt_session=<value>"` and pass `-H "X-CSRF-Token: <csrf>"` on `POST` requests.

4. Inspect current session:
```bash
curl -i http://127.0.0.1:8000/auth/me \
  -b "mathcdt_session=<value>"
```

5. Practice flow:
```bash
# Create attempt
curl -X POST http://127.0.0.1:8000/practice/attempts \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <csrf>" \
  -b "mathcdt_session=<value>" \
  -d '{"exercise_id":"1","client_attempt_key":"c0a80101-0000-0000-0000-000000000001"}'

# Submit step 1 (2x+6=10)
curl -X POST http://127.0.0.1:8000/practice/attempts/1/steps \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <csrf>" \
  -b "mathcdt_session=<value>" \
  -d '{"position":1,"equation_text":"2x+6=10","client_submission_key":"c0a80101-0000-0000-0000-000000000002","expected_state_version":"0"}'

# Submit step 2 (2x=4)
curl -X POST http://127.0.0.1:8000/practice/attempts/1/steps \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <csrf>" \
  -b "mathcdt_session=<value>" \
  -d '{"position":2,"equation_text":"2x=4","client_submission_key":"c0a80101-0000-0000-0000-000000000003","expected_state_version":"1"}'

# Submit step 3 (x=2)
curl -X POST http://127.0.0.1:8000/practice/attempts/1/steps \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <csrf>" \
  -b "mathcdt_session=<value>" \
  -d '{"position":3,"equation_text":"x=2","client_submission_key":"c0a80101-0000-0000-0000-000000000004","expected_state_version":"2"}'

# Fetch attempt: shows "completed": true
curl http://127.0.0.1:8000/practice/attempts/1 \
  -b "mathcdt_session=<value>"

# List exercises (needs server/seeds/dev_exercises.sql)
curl http://127.0.0.1:8000/practice/exercises \
  -b "mathcdt_session=<value>"

# List my attempts, most recently updated first
curl http://127.0.0.1:8000/practice/attempts \
  -b "mathcdt_session=<value>"
```
Each step requires a fresh `client_submission_key` UUID and the latest `state_version` from the previous response.

### Recommendation flow

Fetch a read-only suggestion with the verified session cookie:

```bash
curl http://127.0.0.1:8000/recommendations \
  -b "mathcdt_session=<value>"
```

To start the suggested exercise, send its `exercise.id` to `POST /attempts`
with a new browser-generated `client_attempt_key` UUID, the same session
cookie, and `X-CSRF-Token`:

```bash
curl -X POST http://127.0.0.1:8000/attempts \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: <csrf>" \
  -b "mathcdt_session=<value>" \
  -d '{"exercise_id":"<suggested-id>","client_attempt_key":"c0a80101-0000-0000-0000-000000000010"}'
```

The recommendation does not create an attempt. After the POST succeeds, a
new GET skips that exercise for this account. Other exercises are available
through `GET /exercises`.

6. Log out:
```bash
curl -i -X POST http://127.0.0.1:8000/auth/logout \
  -H "X-CSRF-Token: <csrf>" \
  -b "mathcdt_session=<value>"
```
Returns `204 No Content`. The old cookie now gets `403 Forbidden`:
```bash
curl -i http://127.0.0.1:8000/auth/me \
  -b "mathcdt_session=<value>"
```

7. Forgot password and reset:
```bash
# Request reset (returns 202 Accepted)
curl -i -X POST http://127.0.0.1:8000/auth/forgot \
  -H "Content-Type: application/json" \
  -d '{"email":"student@example.test"}'

# Reset password with token from console (returns 204 No Content)
curl -i -X POST http://127.0.0.1:8000/auth/reset \
  -H "Content-Type: application/json" \
  -d '{"token":"<token-from-console>","new_password":"newpassword1"}'
```

### Auth routes

| Route | Purpose |
| --- | --- |
| `POST /auth/register` | Register an unverified account and send a verification link to email |
| `GET /auth/verify` | Verify email address using token from verification link (idempotent; does not log in) |
| `POST /auth/login` | Authenticate with email and password; issues `mathcdt_session` cookie and CSRF token |
| `GET /auth/me` | Return current account ID, email, and CSRF token for the authenticated session |
| `POST /auth/logout` | End session across all devices (increments `session_epoch`) and clear session cookie |
| `POST /auth/forgot` | Request password reset instructions and token sent to email |
| `POST /auth/reset` | Set new password with token; increments `session_epoch` and voids pending reset links |

Policy: `docs/project/Specifications.md`, section "DEC09 — v1 account-security profile".

### Practice routes

All practice routes need a verified session cookie; `POST` routes also need `X-CSRF-Token`.

| Route | Purpose |
| --- | --- |
| `GET /practice/exercises` | List reviewed, non-retired exercises with this account's `has_attempt` and `completed` |
| `POST /practice/attempts` | Start an attempt; resending the same `client_attempt_key` returns the same attempt |
| `GET /practice/attempts` | List this account's attempts, most recently updated first |
| `GET /practice/attempts/{attempt_id}` | Resume an attempt with its steps, checks, and current path |
| `POST /practice/attempts/{attempt_id}/steps` | Submit or revise a step (201); needs a fresh `client_submission_key`, the latest `expected_state_version`, and `equation_text` of at most 1024 characters |
| `POST /practice/attempts/{attempt_id}/checks` | Re-check a step whose current check is `check_failed` (201); body `{step_id, expected_state_version}` |

Interactive API docs: `http://127.0.0.1:8000/docs`.
