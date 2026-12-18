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
| Database access | psycopg | SQL repositories and migrations `001` through `012`. |
| Mathematical verification | STACK REST and Goemaxima | The only checking engine (`stack_v1`). Checks step chains with `EquivFirst` and terminal forms for equations, evaluation, expansion, factoring, and prime factorization. Checks final answers with `Diff`, `Int`, `EqualComAss`, and `Sets` for derivatives, antiderivatives, vectors, and sets. Previews authored exercises and verifies worked tutoring sequences. |
| Math entry and display | MathLive and KaTeX | Enters math in the browser, submits Maxima-compatible text, and renders formulas. The server normalizes MathLive output (spaces before `(`, missing `*`, decimals) before STACK. |
| LLM | Hosted Gemini API (default) and optional OpenAI-compatible authoring provider | Contextual Vietnamese tutoring (`gemini-2.5-flash`) with a separately verified worked-math path, and structured-output AI exercise authoring (`ai-generate`, `ai-classify`, `ai-generate-batch`, `ai-refine-batch`) using Gemini (`gemini-3.5-flash-lite` by default via `GEMINI_AUTHORING_MODEL`) or an optional OpenAI-compatible `/v1/chat/completions` provider (`AUTHORING_PROVIDER=openai_compat`), validated via STACK before publication. |

## Authoring AI provider configuration

Hosted Gemini remains the default authoring provider when `AUTHORING_PROVIDER` is unset or set to any value other than `"openai_compat"`. Setting `AUTHORING_PROVIDER=openai_compat` routes single-item (`ai-generate`, `ai-classify`) and batch (`ai-generate-batch`, `ai-refine-batch`) authoring calls to `OpenAICompatAuthoringProvider` (`server/src/modules/practice/authoring_openai_compat.py`).

| Variable | Default | Purpose |
| --- | --- | --- |
| `AUTHORING_PROVIDER` | unset (Gemini default) | Set to `openai_compat` to use the OpenAI-compatible chat-completions adapter for exercise authoring and batch refine interpretation; Gemini remains default. |
| `OPENAI_COMPAT_BASE_URL` | `http://127.0.0.1:1338` | Base URL for the OpenAI-compatible provider (trailing `/` and `/v1` are tolerated before appending `/v1/chat/completions`). |
| `OPENAI_COMPAT_MODEL` | `auto` | Model identifier sent in the chat-completions `model` field. |
| `OPENAI_COMPAT_API_KEY` | unset | Optional Bearer token (`Authorization: Bearer ...`); takes precedence over HTTP Basic auth when non-empty. |
| `OPENAI_COMPAT_BASIC_USER` | unset | Optional HTTP Basic auth username used alongside `OPENAI_COMPAT_BASIC_PASSWORD` when no API key is set. |
| `OPENAI_COMPAT_BASIC_PASSWORD` | unset | Optional HTTP Basic auth password (environment variable only; never commit or print values). |
| `OPENAI_COMPAT_JSON_MODE` | `1` | Sends `"response_format": {"type": "json_object"}` by default; set to `0` to omit `response_format` while still extracting the first JSON object and retrying once on malformed replies. |
| `OPENAI_COMPAT_TIMEOUT_SECONDS` | `90.0` | Positive finite per-attempt HTTP timeout in seconds (Gemini authoring default is `45` seconds via `TIMEOUT_MS`). |
| `OPENAI_COMPAT_MAX_CONCURRENT_CALLS` | `1` | Integer `>= 1` bounding concurrent provider calls during `ai-generate-batch` and `ai-refine-batch` (Gemini default is `4`). |
| `OPENAI_COMPAT_REQUEST_BUDGET_SECONDS` | `360.0` | Non-negative finite per-request deadline budget in seconds for `ai-generate-batch` (Gemini default is `135` seconds). |

See the [STACK migration notes](../math-checker/stack-migration.md) for the Docker profile and local checker setup.
