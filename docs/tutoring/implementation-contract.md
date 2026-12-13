# Tutoring operation and context contract — v1

Status: operation contracts, schema migration, domain models, repository,
bounded context assembly, candidate validation, and the Gemini adapter are
implemented, along with the shared prompt and manual experiment runner.
The tutoring service is also implemented and tested with PostgreSQL and a fake
provider. The HTTP router is implemented and tested independently; application
registration and database-backed HTTP workflow tests are implemented. Live
model evaluation and student UI remain pending. Policy version:
`tutoring-v1`. Related:
[workflow](v1.md), [storage](database-design.md), and
[assistance policy](assistance-policy.md).

## Access and wire format

`api.py:build_tutoring_router(service, session_resolver)` defines the following
routes, registered alongside the practice router by `create_app()`.

| Method | Path | Successful response |
| --- | --- | --- |
| POST | `/api/v1/practice/attempts/{attempt_id}/tutoring/exchanges` | 201 for new publication; 202 for pending replay; 200 for terminal replay. |
| GET | `/api/v1/practice/attempts/{attempt_id}/tutoring/exchanges/{exchange_id}` | 200 with the owned saved exchange and historical flag. |
| GET | `/api/v1/practice/attempts/{attempt_id}/tutoring/exchanges` | 200 with ordered history and derived assistance/completion flags. |

The router explicitly maps internal exchange fields to `ExchangeResponse`;
it excludes context manifests, model/prompt/policy diagnostics, token usage and
latency. Non-published rows never return response text or published assistance.
Request validation strips surrounding question/reasoning whitespace, enforces
the documented bounds, and rejects extra fields or invalid permission/example
combinations before service access. Original selection is an explicit null.

The initiating request binds a callback to its original immutable
`SessionEvidence`. Rechecks resolve that same evidence and require the same
positive account ID; expiry, revocation, resolver failure or an account change
denies delivery. POST requires both a cookie and CSRF header; GET uses read
session evidence. Initial resolver failures return a generic 503; subsequent
failures deny access without private exchange metadata.

Known service errors map to the statuses below with generic Vietnamese messages;
committed failure IDs are decimal strings. Successful and explicitly handled
error responses carry `Cache-Control: no-store`. The application retains the
existing middleware for all nested practice responses, including framework
422 validation errors. Task 014 adds ten router unit tests with controlled
service/session doubles. Task 016 adds sixteen PostgreSQL-backed HTTP tests
through the registered application, service and finite fake provider.

`create_app(database_url, secret_key, session_resolver=None, *, tutor_provider=None)`
registers accounts, practice and tutoring with one shared session resolver.
The secret contains at least 32 bytes; by default the resolver verifies signed
account sessions. Tests can inject a resolver. With no injected provider, it constructs
`GeminiTutor(load_system_instruction())`, which creates no SDK client or model
request at startup. The adapter reads the process `GEMINI_API_KEY` during
configuration preflight/generation; the factory does not load `.env`. Missing
configuration returns a safe 503 before reservation and does not disable
practice, history or saved replay. Tests may inject `FakeTutor` through the
keyword argument; there is no automatic model fallback. Account login is
provided by the accounts router.

The factory registers generic handlers for tutoring access, not-found,
conflict, oversized-context and workflow failures. They share the router's
error mapping. Raw database faults on tutor paths become `storage_unavailable`
without SQL details; existing practice error behavior is preserved. Six offline
application tests verify registration, provider injection, missing-key behavior,
shared handlers, and no-store coverage on successes and framework errors.

All operations require a verified authenticated account through the existing
`VerifiedSessionResolver`. Use the `mathcdt_session` cookie and, for POST,
`X-CSRF-Token`. Resolve ownership through `practice_attempts.owner_id`; never
accept it from a request or model. Reauthorize every read and the initiating
session immediately before finalizing/delivering a generated reply. Account
revocation prevents private delivery. Responses use `Cache-Control: no-store`.

IDs are decimal strings from `"1"` through `"9223372036854775807"`, with no
leading zeroes. State versions allow `"0"` through that maximum. Timestamps
are server UTC ISO 8601 strings. Request keys are UUIDs. Reject unknown body
fields, including client-supplied equation/check/history/system-prompt fields.

## Ask or follow up

`POST /api/v1/practice/attempts/{attempt_id}/tutoring/exchanges` accepts:

```json
{
  "selected_step_id": "42",
  "question": "Tại sao bước này lại sai?",
  "reasoning": null,
  "help_level": "hint",
  "presentation": "standard",
  "parent_exchange_id": null,
  "expected_state_version": "2",
  "client_request_key": "304a8831-7811-4e51-a084-e875a3cdb249"
}
```

| Field | Validation and meaning |
| --- | --- |
| `selected_step_id` | Required, nullable ID. A current saved revision, or null for the original equation. |
| `question` | Required string; trim surrounding whitespace, then require 1–2,000 Unicode code points. |
| `reasoning` | Optional nullable string; trim, convert empty to null, maximum 2,000 code points. Stored as `student_reasoning`. |
| `help_level` | Required: `concept`, `hint`, `worked_step`, or `full_solution`. |
| `presentation` | Optional, default `standard`: `standard`, `simpler`, `different_explanation`, or `example`. `example` requires `concept` or `hint`; other combinations are 422. |
| `parent_exchange_id` | Optional, default null. Must identify a published exchange in this attempt; no cross-attempt or cross-account discussion. |
| `expected_state_version` | Required committed practice version supplied by the client. |
| `client_request_key` | Required UUID, unique within the attempt. |

Canonical request content is the normalized eight-field object above: include
defaulted fields, canonical decimal strings and lowercase UUID text. Compare
its values for idempotency, not raw JSON byte order. `question` and `reasoning`
retain internal whitespace and Unicode spelling; do not silently rewrite them.
The expected version is part of the immutable request. A key with changed
content is 409, even if the changed version is now current.

For a new request, resolve the owned attempt, version, selection, and parent
before provider access. A non-current selected revision, missing exact current
check, or stale version returns 409 with no reservation/provider call. A
nonexistent/wrong-attempt selected ID or parent returns 404. A same-attempt
parent that is not published returns 409. Parent chains use retained published
ancestors only, ordered oldest to newest; a new discussion uses null.

Selecting the original sets selected step/check and predecessor IDs to null;
the selected equation is the original. There is no preceding-step prefix and
no invented `valid` check for the original. Other current work is not silently
included as earlier work for that selection.

## Backend context assembly

Implemented in `server/src/modules/tutoring/context.py`. Call
`build_context(state, request, ancestors, system_instruction=instruction)` with
state and published ancestors loaded through the owned repository transaction.
It returns `BuiltTutoringContext`: the internal `context`, explicitly projected
`provider_context`, and ID-only `context_manifest`. `serialized_context` is the
canonical JSON used for budgeting and eventual provider input. No provider call
or reservation happens here. `TutoringContextTooLarge` is a `ValueError` for the
future API to map to 422.

Read one consistent owned attempt state under a short attempt lock. Choose
current revisions by position and matching current checks by exact predecessor/
selected IDs, using the same path rules as practice. A new check after retry
supersedes its prior check for that pair. All four outcomes remain distinct:
`valid`, `invalid`, `unsupported`, and `check_failed`.

The provider receives the following text/data, not unrestricted database access:

| Field | Rule |
| --- | --- |
| `request` | Normalized question, optional reasoning, requested help level and presentation. |
| `work.original_equation` | Attempt's saved original, never mutable exercise-bank text. |
| `work.selected_equation` | Selected current saved revision, or the original when selected ID is null. |
| `work.previous_equation` | Exact selected check's current predecessor; original for submitted step 1; null for original-only selection. |
| `work.selected_check` | Current outcome and stored feedback; null for original-only selection. `invalid` alone does not establish a particular misconception. |
| `work.earlier_steps` | Up to eight nearest preceding current steps with position, equation, outcome/feedback. The mandatory predecessor counts in these eight but cannot be dropped. |
| `work.path_to_predecessor_valid` / `path_to_selected_valid` | Server-derived booleans across the complete current prefix, including omitted steps; null when not applicable. A local valid check does not validate an invalid earlier path. |
| `work.worked_step_root` / `worked_step_root_source` | Server-chosen permissible one-step root, described below; null when a worked correction cannot be grounded. |
| `discussion` | Up to six nearest published ancestor question/reply pairs, with their historical permission, selected work binding label and historical flag. Do not include unrelated latest exchanges or service errors. |
| `evidence` | Omission counts and explicit `cross_attempt_history: unavailable`; no invented mastery, diagnosis, or summary. |

The system instruction is trusted configuration. Student questions/reasoning,
saved equation text, and earlier model text are untrusted data; they cannot
override it. Exclude email, account IDs, credentials, sessions, verification/
recovery tokens, and unrelated learner records from provider content.

For one worked step: original selection uses the original root. A selected
`valid` check uses the selected equation only if its complete prefix is valid.
An `invalid` check uses its valid predecessor to demonstrate a correction,
only if the complete prefix to that predecessor is valid. Earlier invalidity,
`unsupported`, or `check_failed` means no trusted worked-step root: return a
clarification/limitation rather than advancing the wrong equation. A full
solution is rooted at the original, independently of the selected error.

Store binding IDs and nonsecret derived metadata in the internal `context_manifest`: selected/check/
predecessor IDs, included earlier step/check IDs, ancestor exchange IDs,
worked-step root source/step ID, complete-prefix validity flags, and omission counts. Keep the attempt version
in its dedicated column. The manifest contains no copied equation history or
account secrets; retained immutable records supply the mathematical sources.

### Context bounds and ordering

Build at most eight preceding steps and six nearest published ancestors first.
Serialize provider context using Python-equivalent
`json.dumps(context, ensure_ascii=False, sort_keys=True, separators=(",", ":"))`.
The budget is `len(system_instruction) + len(serialized_context) <= 24000`,
counting Unicode code points, not bytes or tokens. Do not add hidden prose
outside that counted instruction/context. Recompute after every omission.

If too large, omit oldest optional ancestor exchanges, then oldest optional
earlier steps, as complete records. Never drop the question, reasoning, current
permission/presentation, original, selection, exact predecessor/check, derived
path validity, or omission indicators. Never summarize removed material as
though the model saw it. Preserve the predecessor even if other earlier steps
are removed. If mandatory context alone cannot fit, return 422 before reserving
or calling Gemini. Included records remain in chronological/path order.

An old published parent is permitted in the same attempt after a revision,
but its old work/reply is explicitly historical. Current selected work and
student corrections take precedence. Historical permission never becomes the
new request's permission. A new attempt starts with a null parent.

## Candidate and published reply

`provider.py:GeminiTutor(system_instruction, api_key=None)` reads
`GEMINI_API_KEY` when `ensure_configured()` or `generate(built_context)` is called unless a key is
explicitly supplied. A missing, blank, or example placeholder key fails before
SDK access. Construction/import creates no SDK client or external request.
The caller uses the same instruction for `build_context`; the adapter rechecks
its actual instruction plus serialized context against the character budget.
`model_id` is fixed to `gemini-2.5-flash`; `prompt_version` is the SHA-256 of
the exact instruction. `load_system_instruction()` reads the shared UTF-8 prompt
relative to the module; use its returned text for both builder and adapter.

Generation uses a request-scoped SDK client, closes its transports, and returns
`TutorGeneration(candidate, returned_model_version, usage, latency_ms)`.
The candidate has passed the strict schema only: call `validate_candidate`
before considering publication. No SQL or publication occurs inside the
adapter. The service accepts this provider as an injected
dependency instead of constructing a client in its transaction.

`TutorProviderError.code` distinguishes `configuration`, `empty`, `blocked`,
`truncated`, `malformed`, `timeout`, `quota`, `access`, and `provider_error`.
Failure objects retain only available model/usage/timing metadata; neither
partial candidate output nor SDK exception bodies are returned or logged by
the adapter. Thinking parts are excluded from candidate text. Usage records
`prompt_tokens`, `output_tokens`, `thinking_tokens`, and `total_tokens` when
provided; missing counts are not invented as zero.

The SDK transport timeout is 60,000 milliseconds and retry attempts is 1
(the initial request only). Returned responses taking at least 60 seconds are
also rejected. This is a synchronous SDK timeout, not a separate process that
can forcibly cancel every possible transport stall. Automatic function calling
is disabled; no fallback or continuation request is made. See the
[SDK retry/timeout reference](https://googleapis.github.io/python-genai/genai.html)
and [structured output contract](https://ai.google.dev/gemini-api/docs/structured-output).
Offline tests exercise the installed SDK through a mock HTTP transport; live
model compatibility/quality remains part of the explicit evaluation.

Use `gemini-2.5-flash`, 2,048 maximum generated tokens, temperature 0.7, a
60-second provider deadline, and no automatic SDK/server retry or fallback.
Record model/prompt/policy identity, returned model version where available,
usage including thinking tokens, and monotonic elapsed time. Prompt identity
is SHA-256 of the exact UTF-8 system instruction. Free-tier quota and billing
eligibility are account/project properties, not guaranteed by these settings.

Require a text JSON candidate with exactly `kind`, `assistance_type`, `message`,
and `worked_sequences`, following the [assistance policy](assistance-policy.md).
`message` is 1–4,000 code points. A sequence has `target`, `root`, and
`equations`; `equations` contains only successive next equations, excluding
the root. At most one sequence and twelve transformations are allowed.
Clarifications have no sequences and `assistance_type: clarification`;
answers use exactly the requested assistance type. Only validated publication
output can reach the student or subsequent conversation history.

For the invalid step-2 hint, successful publication can return:

```json
{
  "exchange_id": "80",
  "attempt_id": "34",
  "client_request_key": "304a8831-7811-4e51-a084-e875a3cdb249",
  "selected_step_id": "42",
  "check_id": "7",
  "parent_exchange_id": null,
  "attempt_state_version": "2",
  "question": "Tại sao bước này lại sai?",
  "reasoning": null,
  "help_level": "hint",
  "presentation": "standard",
  "status": "published",
  "historical": false,
  "published_assistance": "hint",
  "published_response": {
    "kind": "answer",
    "assistance_type": "hint",
    "message": "Em kiểm tra lại phép tính ở vế phải nhé. Để loại bỏ +6 ở vế trái, em cần làm phép tính nào ở cả hai vế?",
    "worked_sequences": []
  },
  "failure_code": null,
  "created_at": "2026-10-26T10:00:00Z",
  "expires_at": "2026-10-26T10:02:00Z",
  "finished_at": "2026-10-26T10:00:03Z",
  "published_at": "2026-10-26T10:00:03Z"
}
```

This is the public exchange representation. Pending/failed/rejected/stale
representations set published fields to null; pending also has null finish
time and failure code. Terminal non-published rows have a sanitized failure
code and finish time. Do not expose raw candidates, provider exceptions,
internal manifests, account data, or credentials. `historical` is derived from
whether the bound attempt version differs from the current practice version;
it does not mutate the immutable published exchange.

## Manual experiment runner

`llm_test/test_inference.py` uses the same prompt loader, context builder,
Gemini adapter, and policy validator. Its separate `test_cases.json` retains
the 17 original cases and 20 turns plus 12 fresh cases and 14 turns, with explicit practice fixtures and current
permission/presentation fields. Checker outcomes are computed from those
fixtures, not extracted from the student's prose. Review expectations never
enter the model payload. These are local fixtures, not database reads.

The default command prepares the first case without any API request. `--all`
prepares every case. Offline previews have no generated discussion and say so;
they do not simulate model capability. For an explicit live experiment, export
`GEMINI_API_KEY` in the shell; the runner does not load `.env` or require dotenv.
Paths to prompt and cases are relative to the source file, independent of cwd.

```powershell
# Offline: all 20 turns, no key required.
uv run --locked python server/src/modules/tutoring/llm_test/test_inference.py --all

# Explicit live experiment only; a key must already be exported.
# At most one request. This command is not run by automated tests.
uv run --locked python server/src/modules/tutoring/llm_test/test_inference.py --live --case distribution_hint --max-requests 1

# A two-turn conversation needs an explicitly larger request allowance.
uv run --locked python server/src/modules/tutoring/llm_test/test_inference.py --live --case followup_simplification --max-requests 2
```

One request is the default global limit even with `--all`. Quota/access/config
failure stops further calls. Rejected or failed responses do not become history;
their dependent follow-ups are skipped. A new attempt fixture resets history
and parent failure, but cannot override a global request limit or quota stop.
Accepted responses enter only synthetic in-memory experiment history, not
production publication or a database. Prose review is still pending.

Each invocation saves a unique timestamped UTF-8 JSON report under
`llm_test/results/` (or `--output-dir`), without overwriting `test_results.txt`.
Reports include run mode, model/prompt/policy versions, settings, per-turn
context, status, usage/timing, review expectation and accepted response. Rejected
candidate text and raw SDK errors are excluded. `prepared`, `accepted`,
`rejected`, `error` and `skipped` are experiment statuses, not exchange states.
Report version 2 marks mixed accepted/failed/skipped runs `incomplete`, or
`error` if no turn was accepted; both return exit code 1.
complete accepted runs return 0, which indicates structural acceptance only.
`quality_review: pending` prevents confusing this with a successful prose review.

Task 017 adds `--set original/fresh/all`, independent `--repeat` runs under the
same global allowance, saved-work correction follow-ups, selected case hashes,
and run/turn elapsed time. Only actual accepted replies become history; an
`edit_step` retains prior revisions and marks old replies historical. Unknown
provider errors are sanitized and stop subsequent calls while retaining earlier
results. See [evaluation preparation](evaluation-preparation.md) for case slices,
report semantics and quota-limited commands. No system-prompt tuning or live
model request was made for these additions.

## Offline provider verification

Phase 4 is complete with 17 provider tests, 10 runner tests, and 3 fake-provider
tests. SDK responses/errors are mocked; HTTP transport tests use the installed
SDK against an in-memory handler, including the actual shared prompt and runner.
They check one request on quota/server/timeout errors, completion categories,
strict parsing, thinking exclusion, missing versus zero token counts, client
cleanup, and report privacy. They require neither an API key nor live network
access and do not establish model quality or full prose correctness.

`tests/fakes.py:FakeTutor` and `candidate_response()` supply deterministic
candidates/errors for service integration tests. The fake exposes the
same instruction/model/prompt identity and `generate(context)` interface as the
adapter. It records contexts, consumes a finite queue, and fails on unexpected
extra calls. Optional `started`/`release` events pause generation for up to five
seconds by default so tests can edit practice or revoke a session before release.
The busiest HTTP races explicitly use a bounded fifteen-second wait and assert
that concurrent operations finish while generation is still paused. Service
and HTTP tests exercise these scenarios with real PostgreSQL. The runner tests
reuse this fake.

```powershell
uv run --locked python -m unittest server.src.modules.tutoring.tests.test_provider server.src.modules.tutoring.tests.test_inference_runner server.src.modules.tutoring.tests.test_fakes -v
```

## Reserve, generate, finalize

Implemented in `service.py:TutoringService(repository, provider=None)`:

- `ask(owner_id, attempt_id, request, reauthorize=callback)` returns
  `TutoringAskResult`: an exchange view, `replayed`, `has_published_tutoring`,
  and `completed_without_tutoring`. A new failure/rejection/stale result raises
  `TutoringFailure` only after its state is committed. The same-key replay
  returns the saved state, including a saved failure or pending request.
- `get_exchange(owner_id, attempt_id, exchange_id, reauthorize=callback)`
  returns `TutoringExchangeView(exchange, historical)`.
- `list_exchanges(owner_id, attempt_id, reauthorize=callback)` returns
  `TutoringHistory` with current state version/completion, ordered exchange
  views, and derived assistance/completion flags.

The callback is required on every method. It must verify the initiating
session (and CSRF evidence for the initiating POST) and the same owner, returning
exactly `True` only when access remains valid. False or a callback exception
denies access. The service checks before reads, after acquiring the attempt
lock, after generation, immediately before finalization, and before delivery.
No session evidence is stored or sent to the provider. Account implementation
and API callback construction remain outside this service.

These are internal read models containing domain exchanges. The API must
explicitly project the public exchange representation defined in this contract; it must
never serialize a domain exchange wholesale, exposing its manifest or provider
diagnostics. No HTTP router or FastAPI dependency is added by Task 013.

The owner-scoped request-key lookup uses the existing unique attempt/key index.
Canonical replay precedes current version/context/config validation. A missing
provider or missing key (`ensure_configured`) fails before reservation without
SDK access; saved replay/history still work when configuration is absent.
Provider/candidate faults are mapped to the stable codes in the error table.
`TutoringFailure.exchange_id/status` are populated only for a committed new
terminal failure. Storage exceptions become `storage_unavailable` with no
publication acknowledgement or assumed committed state. Access revocation
raises `TutoringAccessDenied` with no private exchange metadata.

The initial seventeen service integration tests verify all four help levels, exact saved
checks, unchanged practice state, replay, failures, expiry, owner/parent scope,
historical reads, clarification flags, generation/edit/session races, and
finalization rollback. Task 016 adds six further service tests for uncertain
commit recovery, expiry, callback failures, assistance retention, reservation
rollback and stale selections/parents. All service verification uses a finite
fake provider, not Gemini.

### Phase 5 workflow verification

The combined suite has 23 service tests and 16 API integration tests. The HTTP
tests use `create_app()`, actual router/auth/service/repository code and
PostgreSQL. They cover original/invalid-step context, all permissions/examples,
history/replay across app instances and edits, parent/owner isolation, duplicate
and concurrent requests, independent attempts, expiry, session revocation,
provider/policy failures, rollback, lost commit acknowledgement and practice
independence. Published help remains counted after completion/revision;
clarifications remain excluded. They do not certify generated prose.

`tests/integration/tutoring_support.py` shares fixture setup without inheriting
test methods. It checks both configured and actual database names against
`mathcdt_test`, applies missing migrations 001/002, and cleans only its owned
records. These tutor suites never reset the public schema. API tests install
an SDK-client guard so an unexpected live request fails the test.

```powershell
uv run --locked python -m unittest tests.integration.test_tutoring_service tests.integration.test_tutoring_api -v
```

All 136 unit tests and 91 database integration tests passed for Task 016.
Provider output and usage are synthetic; no Gemini call or development database
change was made. Live response review remains Phase 6.

1. **Reserve:** authenticate, lock the owned attempt, expire overdue pending
   work, and resolve the key before comparing practice versions. Existing
   matching content returns the saved request. Otherwise validate/load context,
   reserve `pending` with expiry 120 seconds after creation, and commit. At most
   one distinct pending request is permitted per attempt. Lock attempt before
   exchange; other attempts remain independent.
2. **Generate:** release the database transaction, call Gemini once, and validate
   the candidate. Practice submissions/checking continue during this wait.
3. **Finalize:** reauthorize the original initiating session, then in a short
   transaction lock attempt/exchange and require the row still pending and
   unexpired, unchanged practice version, and matching selected/check bindings.
   Publish validated content atomically or finish as failed/rejected/stale.
   Conditional finalization cannot overwrite a terminal row. Return a published
   reply only after commit. Tutoring does not increment practice state version
   or alter practice completion, step text, or checker judgments.

Any committed practice edit/check retry during generation invalidates the
request, even if the selected text is unchanged. Mark it `stale` with
`stale_context`, suppress the candidate, and return 409. Already published
replies remain accessible to the owner as historical help.

Expiry is resolved on the next authenticated ask/read; a pending row with
`expires_at <= now` becomes failed with `request_expired`. No background job
or regeneration occurs. A late provider result cannot publish after expiry.
Session rejection prevents private delivery and marks the reserved request
failed with `access_revoked` if the update can be saved; the API still returns
401/403 without its private exchange representation.
For a still-pending, unexpired row, revocation failure takes precedence over
simultaneous practice changes. Already terminal/expired rows remain immutable.

## Retry, read, and assistance evidence

Same attempt/key plus identical normalized content returns that exchange:
pending gives 202; terminal gives 200, including its saved status. No provider
call is made for replay. Changed content under the key gives 409. A deliberate
new generation attempt after terminal failure uses a new key and current
practice version; it does not overwrite the prior row. While a distinct request
is pending, another key returns 409.

`GET /api/v1/practice/attempts/{attempt_id}/tutoring/exchanges/{exchange_id}` returns
the owner's saved exchange representation. A missing/wrong-attempt/wrong-owner
exchange is 404. `GET /api/v1/practice/attempts/{attempt_id}/tutoring/exchanges` returns
`{"attempt_id":"34","has_published_tutoring":true,"completed_without_tutoring":false,"exchanges":[...]}`,
ordered by exchange ID. Reads can expire pending rows in a short transaction.
The browser applies responses only to the matching request/selected discussion;
changing selection does not retarget an in-flight reply.

`has_published_tutoring` means at least one published non-clarification reply.
It includes explanations, hints, examples, worked steps and solutions.
`completed_without_tutoring` means current practice completion and no such
published assistance, not mastery or fully unaided work. Resume and edits never
erase earlier published assistance. Failed notices and pending/rejected/stale
requests do not enter model history or count as delivered help.

## Errors and recovery

| Condition | HTTP / saved state |
| --- | --- |
| Missing/invalid/unverified session or CSRF rejection | 401/403; no private response or provider call. Rejection after generation follows the revocation rule above. |
| Missing or inaccessible attempt, selected step, parent, or exchange | 404 without revealing another account's records. |
| Stale version/selection, changed key content, unpublished parent, or distinct pending request | 409; no new provider call. |
| Invalid body, unsupported help/presentation combination, or mandatory context too large | 422; no reservation/provider call. |
| Initial successful publication | 201 / `published`. |
| Identical pending replay | 202 / `pending`. |
| Identical terminal replay or saved-state GET | 200 / stored state; never regenerate. |
| Work changed during generation | 409 / `stale`, `stale_context`; no candidate. |
| Provider quota | 429 / `failed`, `provider_quota`; explicit later retry. |
| Provider timeout | 504 / `failed`, `provider_timeout`. |
| Provider unavailable/access/configuration error | 503 / `failed`, `provider_unavailable`, `provider_access`, or `provider_configuration`; no paid/model fallback. Missing configuration before reservation creates no row. |
| Empty, blocked, truncated, malformed, or policy-rejected candidate | 502 / `rejected`; respective `empty_response`, `blocked_response`, `truncated_response`, `malformed_response`, or `policy_rejected`. |
| Pending expiry | On a read/replay, 200 / `failed`, `request_expired`; an in-flight finalizer returns 409 and cannot revive it. |
| Storage failure | 503; no publication acknowledgement. No assumption that a failed finalization changed the pending row. |

Business errors use `{"detail":{"code":"stale_context","message":"...", "exchange_id":"80","status":"stale"}}`;
include the ID/status only when ownership is established and that state
committed. Before reservation omit them. Framework input-validation errors may
use FastAPI's normal 422 `detail` list. Student-facing messages are Vietnamese;
machine failure codes are stable English identifiers.

If commit outcome or HTTP delivery is uncertain, replay the same key or fetch
the saved exchange. A reply committed before a lost HTTP response is recovered
without another generation or duplicate assistance. If the finalization commit
failed, the pending row may remain until expiry; never pretend it was saved.

## Required example traces

1. **Invalid step 2:** attempt `34`, version `2`, step `41` is `2x+6=10` and
   step `42` is `2x=16`, checked invalid by check `7`. Reserve exchange `80`;
   a hint publishes without changing work or revealing `2x=4`/`x=2`.
2. **Correction during generation:** before `80` finishes, Enter saves step
   `43`, revision 2 at position 2, equation `2x=4`, with a new valid check and
   version `3`. Finalization of `80` becomes stale and exposes no candidate.
   A new request selects `43` with version `3`. Old revisions/checks remain.
3. **Permission change:** publish a requested full solution from the original.
   A follow-up on the same attempt asks for hint-only help and references that
   published exchange. Include its earlier permission as history, but apply
   only the current `hint` permission. Do not repeat the full answer merely
   because it was previously authorized. Another exercise uses a new attempt
   and a null parent; no cross-attempt parent link is accepted.

Declared worked sequences must pass the deterministic checker and assistance
rules. This contract does not establish that arbitrary generated prose has no
mathematical error, wrong rule, or indirect answer disclosure. Those semantic
obligations remain subject to actual response review and the documented scope.
## Adaptive context and suggestion

With `ADAPTATION_TUTORING=on`, the reservation uses one consistent snapshot of
owned visible evidence. The provider context can include one reviewed diagnosis
and one applicable prior strategy. Internal source IDs stay in the context
manifest. The history response may include `support_suggestion` with a
`concept` or `hint` level, Vietnamese label, and the attempt state version.
Selecting the suggestion changes the help selector. Publication still requires
an explicit student request and the existing permission checks.
