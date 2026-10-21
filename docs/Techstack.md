# MathCDT Technology Stack

MathCDT uses **Next.js (React), TypeScript, and Tailwind CSS** for the frontend, **Python and FastAPI** for the backend, and **PostgreSQL** for persistent storage.

## Main technologies

| Layer | Technology | Role in MathCDT |
| --- | --- | --- |
| Frontend framework | Next.js (React) | Pages, navigation, and interactive account, practice, and tutoring interfaces. |
| Frontend language | TypeScript | Typed frontend code and API response representations. |
| Styling | Tailwind CSS | Styling and responsive layouts for the Vietnamese interface. |
| Backend language | Python | Practice rules, mathematical checking, tutoring coordination, and recommendations. |
| Backend framework | FastAPI | HTTP endpoints, request validation, and integration with backend feature modules. |
| Database | PostgreSQL | Persistent account/session records, exercise metadata, attempts, revisions, checking results, tutoring history, and assistance evidence. |

## Architecture and folder mapping

The backend is a **modular monolith**. Its six feature modules—accounts, catalog, practice, mathematics, tutoring, and recommendations—run within one FastAPI application and communicate through Python interfaces.

| Location | Technology and responsibility |
| --- | --- |
| `web/` | Next.js application using React, TypeScript, and Tailwind CSS. |
| `web/src/app/` | Next.js App Router pages, layouts, and route composition. |
| `web/src/features/` | Frontend interactions grouped by the approved feature structure. |
| `web/src/shared/` | Reusable UI elements and HTTP transport. |
| `server/src/app/` | FastAPI application startup, router registration, and dependency wiring. |
| `server/src/modules/` | Python feature modules, each exposing a small public interface. |
| `server/src/platform/` | Backend configuration, PostgreSQL connection setup, and logging. |

The frontend communicates with FastAPI through HTTP APIs. FastAPI owns learning-access checks, record ownership, business rules, and database access. Frontend validation supports usability; the backend validates requests independently. Next.js rendering and routing do not introduce a second implementation of the learning rules.

PostgreSQL starts as one shared database with records owned by their respective backend modules. Each module accesses another module's records through its public interface. The mathematics module performs its calculations without a database dependency.

The Next.js frontend and FastAPI backend have distinct runtimes. The modular-monolith decision concerns the backend feature modules; it does not require frontend and backend to share a process. Hosting and deployment topology remain to be selected.

## Decisions still open

Exact runtime/package versions, Python database driver or ORM, migration tooling, test tools, hosting, email provider, and LLM provider/model remain undecided. The LLM integration follows the existing scope: an open-source model accessed through an API.

See [Codebase_Structure.md](Codebase_Structure.md) for folder meanings and module ownership, and [Specifications.md](Specifications.md) for behavioral contracts.
