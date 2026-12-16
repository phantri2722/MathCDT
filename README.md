# MathCDT
An adaptive mathematics practice system with step tracking and progressive assistance.

See the [release scope](docs/project/Scope.md) for the planned student, teacher,
and admin capabilities.

The current HTTP API is available under `/api/v1`. See the [OpenAPI contract](openapi.yaml).

## Run locally on Windows

Start Docker Desktop and open PowerShell in the repository root. You’ll also need `uv` and Node.js with npm.

### First-time setup

```powershell
uv sync --locked
npm.cmd --prefix web ci
if (!(Test-Path .env)) { Copy-Item .env.example .env }
uv run --locked python -c "import secrets; print(secrets.token_hex(32))"
```

For a new `.env`, set `SECRET_KEY` to the generated value. Set the PostgreSQL passwords and use the same values in `DATABASE_URL` and `TEST_DATABASE_URL`. Live tutoring requires a valid `GEMINI_API_KEY` in `.env`.

### Start PostgreSQL and the STACK checker

From the repository root, run this each time you start the app.

```powershell
docker compose --profile stack up -d --wait postgres-dev stack
```

Apply the SQL below on first setup. For an existing database, set `$migrationFiles` to only the pending files, in order. For example, if migrations through `009` are already applied, select `010_*.sql`.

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

On an existing database you can preview the import by omitting `--apply`.
Run `uv run --locked python -m evaluation.adaptation.audit_catalog` to find
missing, untagged, or changed exercises.

For the optional `ADAPTATION_RECOMMENDATIONS=embedding` mode (`ADAPTATION_RECOMMENDATIONS=baseline` remains the default), ensure migration `012_add_exercise_embeddings.sql` is applied and backfill public reviewed exercises with a valid `GEMINI_API_KEY` in `.env`:

```powershell
uv run --locked python -m server.backfill_exercise_embeddings --dry-run
uv run --locked python -m server.backfill_exercise_embeddings --prune
```

### Start the API and web app

In a PowerShell terminal at the repository root, run the API and keep the terminal open.

```powershell
$env:MATHCDT_BASE_URL = 'http://localhost:3000'
$env:STACK_API_URL = 'http://127.0.0.1:3080/grade'
uv run --locked uvicorn server.src.app.dev:app --host 127.0.0.1 --port 8001
```

In a second PowerShell terminal at the repository root, run the web app. Repeat the npm install command from first-time setup when the lockfile changes.

```powershell
Set-Location web
$env:MATHCDT_API_URL = 'http://127.0.0.1:8001'
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

Open [MathCDT](http://localhost:3000) or the [interactive API docs](http://127.0.0.1:8001/docs). For a new account, look for the verification link in the API terminal.

To stop the app, press `Ctrl+C` in both terminals and run `docker compose --profile stack stop postgres-dev stack maxima` from the repository root. PostgreSQL keeps local accounts and practice history in its development volume. Sign in with the same credentials when you restart with that volume and the same `DATABASE_URL`.

See the [backend setup guide](server/README.md) and [frontend setup guide](web/README.md) for additional configuration and test commands.
