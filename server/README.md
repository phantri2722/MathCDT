# MathCDT server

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

The development database listens on `localhost:5432`; the test database uses
`localhost:5433`. Check them directly without installing `psql` on Windows:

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
