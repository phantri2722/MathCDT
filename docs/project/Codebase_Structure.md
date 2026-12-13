# MathCDT Codebase Structure


## Directories Structure

```text
MathCDT/
├── openapi.yaml                  # Published HTTP contract for /api/v1
├── pyproject.toml                # Python project and dependencies
├── uv.lock                       # Locked Python dependencies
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

## Module Structure

A module should have the structure like the following example of `practice` module:
```text
practice/
    ├── api.py                    
    ├── service.py
    ├── path.py
    ├── model.py             
    └── repository.py
```
