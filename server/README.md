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

Apply the schema migration followed by the sample exercise seeds to `postgres-dev`
(user `mathcdt`, database `mathcdt_dev`) from the repository root:

```powershell
Get-Content server/migrations/001_create_practice_schema.sql -Raw |
    docker compose exec -T postgres-dev psql -U mathcdt -d mathcdt_dev -v ON_ERROR_STOP=1

Get-Content server/seeds/dev_exercises.sql -Raw |
    docker compose exec -T postgres-dev psql -U mathcdt -d mathcdt_dev -v ON_ERROR_STOP=1
```

In bash:

```bash
cat server/migrations/001_create_practice_schema.sql |
    docker compose exec -T postgres-dev psql -U mathcdt -d mathcdt_dev -v ON_ERROR_STOP=1

cat server/seeds/dev_exercises.sql |
    docker compose exec -T postgres-dev psql -U mathcdt -d mathcdt_dev -v ON_ERROR_STOP=1
```

Start the development server with `MATHCDT_DEV_AUTH=1` from the repository root
(Python >= 3.10 required):

```powershell
$env:MATHCDT_DEV_AUTH="1"
python -m uvicorn server.src.app.dev:app --host 127.0.0.1 --port 8000
```

In bash:

```bash
MATHCDT_DEV_AUTH=1 python -m uvicorn server.src.app.dev:app --host 127.0.0.1 --port 8000
```

### Dev session authentication

The development entrypoint uses a stand-in session resolver:
- Cookie: `mathcdt_session=dev`
- Header: `X-CSRF-Token: dev` (required for unsafe HTTP methods such as `POST`)

Requests are resolved to dev account ID `1` (or the integer value of
`MATHCDT_DEV_ACCOUNT_ID` if set). Never enable this dev authentication outside
localhost.

### Verification walkthrough with curl

1. Create a practice attempt:

```bash
curl -X POST http://127.0.0.1:8000/practice/attempts \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: dev" \
  -b "mathcdt_session=dev" \
  -d '{"exercise_id":"1","client_attempt_key":"c0a80101-0000-0000-0000-000000000001"}'
```

2. Submit step 1 (`2x+6=10`, expected state version `"0"`):

```bash
curl -X POST http://127.0.0.1:8000/practice/attempts/1/steps \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: dev" \
  -b "mathcdt_session=dev" \
  -d '{"position":1,"equation_text":"2x+6=10","client_submission_key":"c0a80101-0000-0000-0000-000000000002","expected_state_version":"0"}'
```

3. Submit step 2 (`2x=4`, expected state version `"1"`):

```bash
curl -X POST http://127.0.0.1:8000/practice/attempts/1/steps \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: dev" \
  -b "mathcdt_session=dev" \
  -d '{"position":2,"equation_text":"2x=4","client_submission_key":"c0a80101-0000-0000-0000-000000000003","expected_state_version":"1"}'
```

4. Submit step 3 (`x=2`, expected state version `"2"`):

```bash
curl -X POST http://127.0.0.1:8000/practice/attempts/1/steps \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: dev" \
  -b "mathcdt_session=dev" \
  -d '{"position":3,"equation_text":"x=2","client_submission_key":"c0a80101-0000-0000-0000-000000000004","expected_state_version":"2"}'
```

5. Fetch the attempt to verify completion:

```bash
curl http://127.0.0.1:8000/practice/attempts/1 \
  -b "mathcdt_session=dev"
```

The response shows `"completed": true`. Note that every step needs a fresh UUID
and the latest state_version from the previous response.
