# MathCDT Codebase Structure

MathCDT uses a **modular monolith**: one backend application and deployment, with features grouped into modules that communicate through explicit interfaces. The initial design uses one database with clear ownership of each module's records.

The approved folders are scaffolded with `.gitkeep` placeholders so Git can retain empty directories. Application code is added as implementation proceeds; the folder structure alone is not a runnable application. The selected frameworks, languages, and database are recorded in [Techstack.md](Techstack.md).

## Folder guide

```text
MathCDT/
├── docs/                         # Product, requirements, and architecture documents
├── server/
│   └── src/
│       ├── app/                  # Backend startup, route registration, dependency wiring
│       ├── platform/             # Configuration, database connection, logging
│       └── modules/              # Backend features and their business rules
│           ├── accounts/         # Registration, verification, sessions, recovery, logout
│           ├── catalog/          # Reviewed exercises and their metadata
│           │   └── content/      # Versioned exercise content and review metadata
│           ├── practice/         # Attempts, revisions, results, completion, saved history
│           ├── mathematics/      # Parsing, exact equivalence, terminal-form recognition
│           │   └── error_patterns/ # Reviewed transformation-error patterns and feedback
│           ├── tutoring/         # Context, assistance permissions, generation, publication checks
│           │   └── prompts/      # Versioned instructions and templates for the model
│           └── recommendations/ # Rules for choosing and explaining subsequent exercises
├── web/
│   └── src/
│       ├── app/                  # Browser routes, page composition, application startup
│       ├── features/             # Student-facing interactions grouped by feature
│       │   ├── accounts/         # Account entry, verification, recovery, logout controls
│       │   ├── catalog/          # Exercise browsing and selection
│       │   ├── practice/         # Step workspace, checking feedback, history, save/resume
│       │   ├── tutoring/         # Selected-step discussion and help-level controls
│       │   └── recommendations/ # Suggested exercises and their explanations
│       └── shared/               # Reusable UI elements and HTTP transport
├── tests/
│   ├── integration/              # Module collaboration, persistence, external adapters
│   ├── architecture/             # Allowed imports and module dependency checks
│   └── e2e/                      # Complete student workflows through the browser
└── evaluation/
    ├── cases/                    # Reviewed tutoring scenarios and expected behavior
    ├── rubrics/                  # Criteria for mathematics, language, relevance, disclosure
    └── profiles/                 # Versioned acceptance settings and assessed configuration
```

`server/src` contains backend implementation; `web/src` contains browser implementation. These source folders do not imply independently deployed backend services. Module-level tests live beside the implementation they exercise; the top-level `tests/` folders cover broader interactions.

## Inside a backend module

Organize files by use case, such as `start_attempt`, `revise_step`, or `request_tutoring`. Add internal folders only when the module grows enough to need them.

| File convention | Meaning |
| --- | --- |
| `public.*` | The module's supported interface and exported types for callers. |
| Use-case files | Actions and rules belonging to that feature. |
| `persistence.*` | Storage operations for records owned by the module, where needed. |
| `provider.*` / `email.*` | External integration details inside tutoring or accounts. |

The `.*` suffix stands for the chosen language's extension. These conventions are not a requirement to create empty files or identical layers in every module.

## Ownership and dependency rules

- **Practice owns consistent attempt state:** steps, revisions, stored checks, completion, tutoring exchanges, and published-assistance evidence. History and save/resume stay here because they must restore the same consistent state.
- **Mathematics owns mathematical judgments:** it has no account, database, or LLM dependency. Practice and tutoring reuse its interface; model output cannot override its judgments.
- **Tutoring owns assistance production and assessment:** it receives authorized practice snapshots, applies permissions and publication checks, and returns a candidate or limitation. Practice rechecks access and revision freshness before accepting publication and records the reply with its assistance evidence. Model calls run outside database transactions.
- **Accounts owns identity and sessions; catalog owns reviewed exercises.** Recommendations consumes authorized evidence and eligible exercises to return a suggestion and a grounded reason.
- Modules call one another through `public.*`, using direct in-process calls. They do not import another module's internals or directly access its storage. Enforce allowed dependencies with architecture checks.
- Keep business rules in their owning module. `platform/` and `web/src/shared/` contain technical support and reusable UI, not shared attempt or learner state.

Evaluation complements software tests: valid equation blocks do not establish that all generated explanations are correct, understandable, or within the requested help level. See [Specifications.md](Specifications.md) and [Quality_Requirements.md](Quality_Requirements.md) for the contracts and remaining acceptance decisions.
