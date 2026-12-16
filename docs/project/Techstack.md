# MathCDT Technology Stack


## Main technologies

| Layer | Technology | Role in MathCDT |
| --- | --- | --- |
| Frontend framework | Next.js (React) | Pages, navigation, and interactive account, practice, and tutoring interfaces. |
| Frontend language | TypeScript | Typed frontend code and API response representations. |
| Styling | Tailwind CSS | Styling and responsive layouts for the Vietnamese interface. |
| Backend language | Python | Practice rules, the STACK adapter, tutoring coordination, the adaptation engine, and recommendations. |
| Backend framework | FastAPI | HTTP endpoints under `/api/v1`, request validation, and the [OpenAPI contract](../../openapi.yaml). |
| Database | PostgreSQL | Persistent account/session records, exercises and authorship, attempts, revisions, checking results, tutoring history, and assistance evidence. |
| Python environment and dependencies | uv | Manages the project environment and locks dependencies for Python 3.11 or newer. |
| Database access | psycopg | SQL repositories and migrations `001` through `009`. |
| Mathematical verification | STACK REST and Goemaxima | The only checking engine (`stack_v1`). Checks step chains with `EquivFirst` and terminal forms for equations, evaluation, expansion, factoring, and prime factorization. Checks final answers with `Diff`, `Int`, `EqualComAss`, and `Sets` for derivatives, antiderivatives, vectors, and sets. Previews authored exercises and verifies worked tutoring sequences. |
| Math entry and display | MathLive and KaTeX | Enters math in the browser, submits Maxima-compatible text, and renders formulas. The server normalizes MathLive output (spaces before `(`, missing `*`, decimals) before STACK. |
| LLM | Hosted Gemini API | Contextual Vietnamese tutoring (`gemini-2.5-flash`) with a separately verified worked-math path, and structured-output AI exercise generation/classification for teachers (`gemini-3.5-flash-lite` by default via `GEMINI_AUTHORING_MODEL`), validated via STACK preview before publication. |

See the [STACK migration notes](../math-checker/stack-migration.md) for the Docker profile and local checker setup.
