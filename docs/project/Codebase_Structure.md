# MathCDT codebase structure

The browser reaches FastAPI through the Next.js API proxy. FastAPI stores accounts and practice records in PostgreSQL, calls STACK/Goemaxima for mathematical verification, and calls the hosted Gemini API for tutoring.

| Path | Responsibility |
| --- | --- |
| `server/src/app/` | Backend startup and routing under `/api/v1`. |
| `server/src/modules/accounts/` | Registration, verification, sessions, recovery, roles, and account management. |
| `server/src/modules/practice/` | Exercise listing, authoring and preview, attempts, revisions, check retry, completion, and history. |
| `server/src/modules/mathematics/stack_v1.py` | Authoring and learner input checks, STACK requests, verdict mapping, solved-form detection, and preview. |
| `server/src/modules/tutoring/` | Context, assistance permissions, generation, and verification of worked mathematics through STACK. |
| `server/src/modules/recommendations/` | Fixed-order suggestions from the current student's unattempted exercises. |
| `server/migrations/` and `server/seeds/` | Database changes and development exercises. |
| `web/src/app/` | Pages and API proxy routes. |
| `web/src/features/` | Account flows, exercise catalog and creation, workspace, and practice history. |
| `web/src/shared/math/` | MathLive input, Maxima conversion, and KaTeX rendering. |
| `web/src/shared/learning/` | Client state and API operations for exercises, attempts, recommendations, and tutoring. |
| `tests/integration/` and `web/tests/e2e/` | Backend integration tests and browser workflow tests. |

See the [OpenAPI contract](../../openapi.yaml) for routes and the [STACK migration notes](../math-checker/stack-migration.md) for checker deployment.
