# MathCDT
An adaptive mathematics practice system with step tracking and progressive assistance.

See the [release scope](docs/project/Scope.md) for the planned student, teacher,
and admin capabilities.

The current HTTP API is available under `/api/v1`. See the [OpenAPI contract](openapi.yaml).

From the repository root, run `uv sync --locked` to set up the Python environment.
See the [backend setup guide](server/README.md) for PostgreSQL and API startup,
and the [frontend setup guide](web/README.md) for running the web app.
