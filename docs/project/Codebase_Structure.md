# MathCDT codebase structure

The browser reaches FastAPI through the Next.js API proxy. FastAPI stores accounts and practice records in PostgreSQL, calls STACK/Goemaxima for mathematical verification, and calls the hosted Gemini API for tutoring and AI-assisted exercise authoring.

| Path | Responsibility |
| --- | --- |
| `server/src/app/` | Backend startup and routing under `/api/v1`. |
| `server/src/modules/accounts/` | Registration, verification, sessions, recovery, roles, and account management. |
| `server/src/modules/practice/` | Exercise listing, authoring (`POST`/`PATCH`/`DELETE /exercises` with `problem_kind`, `assume_pos`, and `statement`), AI-assisted exercise authoring (`authoring_ai.py`, `POST /exercises/ai-generate`, `POST /exercises/ai-classify`, configurable via `GEMINI_AUTHORING_MODEL`), preview, attempts, revisions, check retry, completion, and history. |
| `server/src/modules/mathematics/stack_v1.py` | The single STACK adapter for the nine `problem_kind` values: step-chain `equiv` kinds (`equation`, `evaluate`, `expand`, `factor`, `prime_factor`) and final-answer `algebraic` kinds (`derivative`, `integral`, `vector`, `set`). Authoring and learner input allowlists per kind, MathLive input normalization, STACK requests, verdict and terminal-form mapping, and teacher preview. |
| `server/src/modules/tutoring/` | Context, assistance permissions, generation, and verification of worked mathematics through STACK. |
| `server/src/modules/recommendations/` | Suggestions from the current student's unattempted exercises: fixed order by default, or targeted and profile modes that use adaptation evidence. |
| `server/src/modules/adaptation/` | Reviewed error patterns, strategies, and the five-component learner model derived on read from committed evidence. Feeds recommendations and optional tutoring support. See [Adaptation](Adaptation.md). |
| `server/migrations/` | Migrations `001` through `009`, applied in numeric order. The number `002` is used by two files, `002_add_account_credentials.sql` and `002_create_tutoring_exchanges.sql`. `006` adds adaptation metadata, `007` check ordering, `008` `problem_kind`, `assume_pos`, and `statement`, and `009` the four final-answer kinds. |
| `server/seeds/` | Development data. `dev_exercises.sql` loads 74 exercises covering all nine `problem_kind` values and `dev_adaptation_metadata.sql` loads reviewed skills and error patterns. |
| `evaluation/adaptation/` | Replay of synthetic traces against the baseline, targeted, and profile selectors. |
| `web/src/app/` | Pages and API proxy routes. |
| `web/src/features/` | Account flows, `exercises/exercise-catalog.tsx` (create, edit, delete, and preview exercises by `problem_kind`, `assume_pos`, and `statement`), `teacher/` (`teacher-workspace.tsx`, `exercise-author-form.tsx`, `skill-picker.tsx`) for manual and AI-assisted exercise authoring, assignments, and read-only student attempt review, `practice/practice-workspace.tsx` (shows the `statement` and a `Chấm đáp án cuối` badge for final-answer kinds), and practice history. |
| `web/src/shared/math/` | MathLive input (`math-step-input.tsx`), Maxima conversion and KaTeX rendering (`maxima.ts`). |
| `web/src/shared/learning/` | Client state and API operations for exercises, AI exercise generation/classification, attempts, recommendations, and tutoring, plus the Vietnamese labels and hints for each `problem_kind`. |
| `web/src/shared/preferences/` | Client-side UI preferences (`preferences-context.tsx`, `sound.ts`) for light/dark theme, normal/large font scale, and optional feedback sound persisted in `localStorage` (`mathcdt:ui-preferences`). |
| `tests/integration/` and `web/tests/e2e/` | Backend integration tests and browser workflow tests. |

See the [OpenAPI contract](../../openapi.yaml) for routes and the [STACK migration notes](../math-checker/stack-migration.md) for checker deployment.
