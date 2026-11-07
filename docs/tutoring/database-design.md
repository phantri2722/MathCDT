# Tutoring database design — v1

Status: migration `002_create_tutoring_exchanges.sql`, domain models, and the
owned repository are implemented and verified in `mathcdt_test`. Context
assembly, publication policy, provider, and service are also implemented;
The HTTP router and application wiring are implemented. No development database
migration was applied for these tasks.
Read with the [workflow](v1.md), [operation contract](implementation-contract.md),
and [assistance policy](assistance-policy.md).

## One additional table

Keep `accounts`, `exercises`, `practice_attempts`, `practice_steps`, and
`practice_checks`. Add only **`tutoring_exchanges`**, bringing this slice to six
tables. One exchange is one student request and its eventual published reply
or terminal failure. Follow-ups use a parent exchange; no conversations,
messages, context-copy, job, or separate assistance-event table is needed.

The existing tables already provide the mathematical context:

| Information | Source |
| --- | --- |
| Owner and original equation | `practice_attempts.owner_id` and its immutable `original_equation` copy. |
| Selected and preceding equations | Retained `practice_steps` revisions. |
| Exact predecessor, selected check, and feedback | Retained `practice_checks` rows and the current practice path. |
| Previous published questions/replies | Ancestors in `tutoring_exchanges`. |

Resolve ownership through the attempt. Do not duplicate `owner_id` in the new
table, copy all equations into it, or query mutable exercise text to reconstruct
an existing attempt. The model receives bounded pedagogical context assembled
by the service, not database access.

## Columns

Required means `NOT NULL`; optional means SQL null is permitted. API IDs and
versions travel as decimal strings, while the database uses numeric types.

| Column | PostgreSQL type | Required / default | Meaning |
| --- | --- | --- | --- |
| `id` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Required, primary key | Exchange identity. Gaps are normal. |
| `attempt_id` | `BIGINT` | Required | Owned practice attempt. |
| `client_request_key` | `UUID` | Required | Client-generated idempotency key within this attempt. |
| `selected_step_id` | `BIGINT` | Optional | Exact selected revision, not merely a position. Null selects the original equation. |
| `check_id` | `BIGINT` | Optional | Exact current check selected by the server for that revision. Null only with original selection. |
| `parent_exchange_id` | `BIGINT` | Optional | Published previous exchange in the same attempt; null starts a discussion. |
| `attempt_state_version` | `BIGINT` | Required | Expected practice version accepted at reservation. |
| `context_manifest` | `JSONB` | Required | Source IDs, root binding, and omission counts for the bounded context. |
| `question` | `TEXT` | Required | Trimmed student question, 1–2,000 Unicode code points. |
| `student_reasoning` | `TEXT` | Optional | API `reasoning`; trimmed, at most 2,000 code points, empty becomes null. |
| `help_level` | `TEXT` | Required | `concept`, `hint`, `worked_step`, or `full_solution`. |
| `presentation` | `TEXT` | Required, default `standard` | `standard`, `simpler`, `different_explanation`, or `example`. |
| `status` | `TEXT` | Required, default `pending` | `pending`, `published`, `failed`, `rejected`, or `stale`. |
| `published_response` | `JSONB` | Optional | Permitted, validated response object; only populated for publication. |
| `published_assistance` | `TEXT` | Optional | Actual published type: the requested help level, or `clarification`. |
| `model_id` | `TEXT` | Required | Configured model, initially `gemini-2.5-flash`. |
| `prompt_version` | `TEXT` | Required | Lowercase SHA-256 hex digest of the exact UTF-8 system instruction sent, excluding per-request context. |
| `policy_version` | `TEXT` | Required | Initially `tutoring-v1`. |
| `returned_model_version` | `TEXT` | Optional | Provider-returned version when available. |
| `usage` | `JSONB` | Optional | Available prompt/output/thinking/total token counts; unknown values are not invented as zero. |
| `latency_ms` | `INTEGER` | Optional | Nonnegative monotonic elapsed milliseconds for the provider attempt. |
| `failure_code` | `TEXT` | Optional | Sanitized stable code from the operation contract; never raw exceptions or credentials. |
| `created_at` | `TIMESTAMPTZ` | Required, server time | Committed reservation time. |
| `expires_at` | `TIMESTAMPTZ` | Required | Server-set deadline, initially `created_at + 120 seconds`. |
| `finished_at` | `TIMESTAMPTZ` | Optional | Terminal transition time. |
| `published_at` | `TIMESTAMPTZ` | Optional | Same terminal time for published replies only. |

Normalize the eight-field request exactly as specified in the operation
contract. Its expected version is `attempt_state_version`, and `reasoning`
maps to `student_reasoning`; do not add a second request copy or version column.
The server-selected check and generated context/configuration are bindings,
not browser-authoritative request content.

`usage`, `returned_model_version`, and `latency_ms` may be stored at finalization
for published, rejected, failed, or stale requests when actually observed.
For example, a timeout has no known token counts but can have elapsed time.
These diagnostics do not make a response published assistance. Do not store raw
rejected model text in `published_response` or include it in later model history.

## Relationships and indexes

The additive migration 002 leaves migration 001 unchanged. It adds
the new table and the unique referenced check tuple below; it does not rewrite
practice rows or change their meaning.

| Constraint | Purpose |
| --- | --- |
| Primary key on exchange `id` | Global exchange identity. |
| `UNIQUE(attempt_id, id)` on exchanges | Target for same-attempt parent references. |
| `UNIQUE(attempt_id, client_request_key)` | One row per client request in an attempt. |
| Foreign key `attempt_id` → `practice_attempts(id)` | Attempt must exist. |
| Foreign key `(attempt_id, selected_step_id)` → `practice_steps(attempt_id, id)` | Selected revision belongs to this attempt; referenced unique tuple already exists. |
| Add `UNIQUE(attempt_id, step_id, id)` on `practice_checks` | Target for a check bound to this attempt and selected revision. |
| Foreign key `(attempt_id, selected_step_id, check_id)` → `practice_checks(attempt_id, step_id, id)` | Check belongs to the exact selected revision and attempt. |
| Foreign key `(attempt_id, parent_exchange_id)` → `tutoring_exchanges(attempt_id, id)` | Parent belongs to this attempt. |
| Partial unique index on `attempt_id WHERE status = 'pending'` | At most one pending request in an attempt, including concurrent inserts. |

All foreign keys use `ON DELETE RESTRICT` and PostgreSQL's default `NO ACTION`
on key updates. Retained work/history is not silently deleted. Parent IDs must
be positive and less than the new exchange's ID; this row-local check prevents
self-links and cycles. The service additionally requires a published parent.

Add B-tree indexes on `(attempt_id, selected_step_id, check_id)` and
`(attempt_id, parent_exchange_id)`. The first covers both selected/check foreign
key access paths. Existing `(attempt_id, id)` supports ordered history reads,
and the client-key index supports replay. These left-prefix indexes also cover
attempt lookups. Do not add redundant single-column indexes or a generic GIN
index: this version does not search inside JSONB.

Original-equation requests have **both** `selected_step_id` and `check_id`
null. Step requests have both present. Add an explicit null-pair check because
PostgreSQL's normal composite foreign-key matching skips a reference containing
null; a foreign key alone does not enforce this pairing.

## Database checks and service rules

Use `TEXT` plus checks for small allowed-value sets; no enum or lookup table is
needed. Apply these row-local database checks in migration 002:

- IDs are positive when present; the practice version is nonnegative.
- Question and present reasoning meet the documented character bounds and
  are nonblank. Service Unicode trimming remains authoritative normalization;
  SQL nonblank/length checks are a second line of defense.
- Help level, presentation, status, and published assistance use the allowed
  values. `example` presentation requires `concept` or `hint`.
- Model/policy names are nonblank. Prompt hash matches 64 lowercase hex digits.
- Manifest and present response/usage are JSON objects, not arrays or JSON null.
- `latency_ms >= 0` when present; `expires_at > created_at`;
  terminal `finished_at >= created_at`.
- Lifecycle nullability follows the table below. A published response's
  `assistance_type` agrees with `published_assistance`. An answer's actual type
  agrees with `help_level`; a clarification's actual type is `clarification`.
  Require the JSON fields involved in these checks explicitly: SQL null from a
  missing JSON key must not accidentally pass a nullable equality check.

| Status | Response / assistance / published time | Finish time | Failure code |
| --- | --- | --- | --- |
| `pending` | All null | Null | Null |
| `published` | All present; `published_at = finished_at < expires_at` | Present | Null |
| `failed`, `rejected`, `stale` | All null | Present | Present and nonblank |

Candidate JSON shape, equation checks, message bounds, current selection,
published parent status, and ownership are service/publication checks. A
foreign key proves that a referenced row exists in the right attempt, not that
it is current, published, or mathematically suitable.

Terminal immutability is enforced by the repository workflow: finalization
updates only a still-pending, unexpired matching request. Once terminal, the
service never edits its request, bindings, diagnostics, or published output.
Row-local checks alone cannot prevent arbitrary SQL from changing an old row;
this design does not claim a database trigger or protection from administrators.
`historical` and assistance flags are derived at read time, not stored updates
to immutable rows.

## Context manifest

The manifest records what was included, not another copy of the conversation
or mathematical history. Example for invalid step 2:

```json
{
  "selected_step_id": "42",
  "check_id": "7",
  "predecessor_step_id": "41",
  "earlier_steps": [{"step_id": "41", "check_id": "6"}],
  "ancestor_exchange_ids": [],
  "worked_step_root_source": "predecessor",
  "worked_step_root_step_id": "41",
  "path_to_predecessor_valid": true,
  "path_to_selected_valid": false,
  "omitted_earlier_step_count": 0,
  "omitted_exchange_count": 0
}
```

For original selection, selected/check/predecessor IDs and root step ID are
null, earlier steps are empty, and root source is `original`. The selected
path-validity values are null when not applicable. The state version lives in
its dedicated column. Retain derived complete-prefix validity alongside source
IDs because included-step IDs alone do not explain an omitted invalid prefix.
Missing cross-attempt evidence is explicit in provider context, not invented
as a learner-success record.
The exact manifest is built after the context-size omission rules are applied.

The original and saved step/check rows must remain immutable and retained for
this manifest to identify its mathematical sources. Published ancestor rows
similarly supply the prior question/reply. Neither a manifest nor a prompt hash
alone proves a reply's mathematical or pedagogical quality. This is a source
and omission trace, not a promise of byte-for-byte replay of the entire provider
request or an archive of every previous prompt's contents.

## Reservation, generation, and finalization

1. **Reserve in one short transaction.** Authenticate and lock the owned
   attempt, then its exchange rows. Expire any overdue pending request; resolve
   the client key before checking the current practice version. For a new key,
   validate selection/parent, build the consistent bounded context, insert
   `pending` with the accepted version, immutable request/configuration and
   manifest, and commit. No provider call occurs if reservation fails.
2. **Call Gemini without an open database transaction.** Ordinary Enter/check
   requests can update the attempt while generation is in progress. Validate
   candidate structure, permission, and declared mathematics before publication.
3. **Reauthorize and finalize in another short transaction.** Recheck the
   initiating session, lock attempt then exchange, and require pending status,
   unexpired deadline, unchanged practice version, and matching selected/check
   bindings. Publish permitted output atomically or finish in the applicable
   failure state. A conditional update cannot overwrite a terminal request.
4. **Acknowledge only after commit.** A provider reply is not a durable-save
   acknowledgement. Commit failure leaves publication uncertain; fetch/replay
   the same request instead of automatically generating another answer.

Use one consistent lock order, attempt before exchange, including expiry and
read-triggered cleanup. The partial pending index is based on stored `status`,
not `now()`; an expired row remains pending until an authenticated ask/read
transitions it. No scheduler, worker, or time-dependent partial index is added.

## Replay, expiry, and saved assistance

- Same attempt/key and identical normalized request returns its existing row:
  pending gives 202, terminal gives 200. A changed field, including expected
  version, is 409. Replay never starts a second provider call.
- The same key remains associated with its original failed or stale row.
  An explicit retry uses a new key and current practice version. Another key
  while one distinct request is pending returns 409.
- At `expires_at <= now`, an authenticated ask/read marks pending work `failed`
  with `request_expired`. Late finalizers cannot revive it. Provider timeout
  is normally earlier at 60 seconds; expiry also recovers abandoned requests.
- A committed practice edit/check retry during generation makes the request
  `stale` with `stale_context`, even if the selected equation's text did not
  change. Do not publish the candidate or modify saved practice work.
- Access revoked during generation prevents private delivery and becomes
  `failed` with `access_revoked` if that update can be committed. Return no
  private exchange representation to the revoked session.
- Empty/blocked/truncated/malformed/policy-rejected output becomes `rejected`;
  quota/timeout/provider failures become `failed`. Use the operation contract's
  exact sanitized codes and HTTP mappings rather than storing raw exceptions.

Owner-scoped history reads join through `practice_attempts`, return exchanges
in ID order, and derive `historical` by comparing bound versus current practice
version. Include only permitted published output in future model history;
failed notices and raw rejected text are not conversation replies.

`has_published_tutoring` means any published non-clarification exchange in the
attempt. This includes explanations, hints, analogous examples, worked steps,
and solutions. Clarification-only replies and ordinary checker feedback do
not count as tutoring assistance. Edits/resume retain prior published help.
`completed_without_tutoring` combines current practice completion with absence
of such help; neither flag establishes mastery, reading, or fully unaided work.
Publishing tutoring never increments practice `state_version`, changes checker
results, or sets mathematical completion.

## Implemented repository interface — Task 005

`TutoringRepository.transaction()` opens one short PostgreSQL transaction and
composes the existing public `PracticeTransaction` on the same cursor.
Its operations are:

| Operation | Behavior |
| --- | --- |
| `load_attempt_state(owner_id, attempt_id, for_update=False)` | Read one consistent owned practice snapshot using the existing path evaluator. |
| `reserve_exchange(...)` | Lock the owned attempt, expire abandoned pending work, resolve canonical request replay before version checks, validate selection/parent, and reserve one pending row. |
| `get_exchange(...)` / `list_exchanges(...)` | Read only the owner's attempt history; list in exchange-ID order. |
| `find_exchange_by_key(owner_id, attempt_id, request_key)` | Resolve replay through the existing attempt/key unique index, after checking ownership. |
| `load_ancestor_exchanges(...)` | Load the selected same-attempt published ancestor chain, oldest first. The later context builder applies the six-exchange/context budget. |
| `expire_pending(...)` | Finish expired requests as `failed`/`request_expired` using current wall-clock time. |
| `finish_exchange(...)` | Conditionally finalize pending, unexpired work; suppress stale bindings, preserve access-revocation failure over concurrent edits, and never rewrite terminal rows. |

All operations resolve ownership before accessing exchanges. Mutation paths lock
the attempt before the exchange. A workflow that reads before reserving should
use `load_attempt_state(..., for_update=True)` immediately to avoid shared-lock
upgrades between concurrent mutating transactions. Provider generation must
occur after the reservation transaction exits and before a new finalization
transaction starts.

`TutoringRequest` normalizes question/reasoning and UUID identity, checks numeric
and text bounds, and includes the expected version in equality. Frozen exchange
records reconstruct that request for replay comparison. The context model is
an internal DTO; it is not a provider payload or context-assembly implementation.
The service reauthorizes sessions and validates candidate
content before calling `finish_exchange`; repository checks alone do not
establish permission or mathematical prose correctness.

Task 005 added eight model unit tests and fourteen repository integration tests.
They cover replay, ownership, expiry (including a deadline crossing during
finalization), parent history, exact revision/check bindings, rollback, stale
responses, terminal immutability, and concurrent reservations. Task 006's raw
schema-constraint tests verify the database guarantees separately.

## Phase 2 verification

Task 006 added `tests/integration/test_tutoring_schema.py` with fourteen tests.
They apply actual migrations 001 then 002 in unique temporary schemas inside
`mathcdt_test`, and drop only those verification schemas afterward. They verify
six tables, exact step/check/parent references, nullable original selection,
unique client keys and pending claims, parent acyclicity, field/lifecycle/JSON
checks, foreign-key index keys, restricted deletes, and row rollback. A forced
failure partway through migration 002 also verifies rollback of its earlier
`ALTER TABLE`. The schema tests do not reset the public tables.

Phase 2 is complete. All 43 unit tests and 51 integration tests passed, including
the existing five-table migration-001 tests. No development data or live model
API was used. Task 013 subsequently added seventeen service integration tests
for session reauthorization, publication policy, replay, concurrency, and
finalization rollback. Task 016 expanded this to 23 service tests and added
16 database-backed API tests, including replay and uncertain commit recovery.

Earlier Task 004 verification applied migrations 001/002 to `mathcdt_test`,
checked valid row shapes, 46 invalid-row rejections, rollback, required indexes,
and competing pending inserts. Verification fixtures were removed; six tables
remain in that test database. No development data was changed.
