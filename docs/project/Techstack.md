# MathCDT Technology Stack


## Main technologies

| Layer | Technology | Role in MathCDT |
| --- | --- | --- |
| Frontend framework | Next.js (React) | Pages, navigation, and interactive account, practice, and tutoring interfaces. Also hosts the `/api` proxy that forwards to the backend. |
| Frontend language | TypeScript | Typed frontend code and API response representations. |
| Styling | Tailwind CSS | Styling and responsive layouts for the Vietnamese interface, alongside per-feature CSS files. |
| Math input and display | MathLive, KaTeX | Student step entry (with fallback text input) and rendering of exercises and steps. `web/src/shared/math/` converts between MathLive, Maxima, and TeX. |
| Backend language | Python | Practice rules, tutoring coordination, and recommendations. |
| Backend framework | FastAPI | HTTP endpoints under `/api/v1`, request validation, and the [OpenAPI contract](../../openapi.yaml). |
| Mathematical checking | STACK (STACK API) with Maxima (Goemaxima) | Step equivalence, terminal-form detection, and teacher problem preview. Run as the Docker Compose `stack` profile and called by `server/src/modules/mathematics/stack_v1.py` through `STACK_API_URL`. |
| Database | PostgreSQL | Persistent account/session records, exercise metadata, attempts, revisions, checking results, tutoring history, and assistance evidence. |
| Database access | psycopg 3 | No ORM: SQL is written directly, and schema changes are ordered files in `server/migrations/`. |
| Python environment and dependencies | uv | Manages the project environment and locks dependencies for Python 3.11 or newer. |
| LLM | Google Gemini API (`gemini-2.5-flash`) via `google-genai` | Tutoring responses, text only. See DEC06 in [Specifications.md](Specifications.md). |
| Local infrastructure | Docker Compose | Development and test PostgreSQL, and the optional STACK and Goemaxima services. |
| Testing | pytest, Playwright | Backend unit and integration tests; browser end-to-end tests. |
| Hosting | Not selected | No deployment target is chosen; the repository only provides local development configuration. |
