# Practice database design — v1

> Historical component reference. For current checking, completion, and schema changes, see the [STACK migration notes](../math-checker/stack-migration.md) and [release scope](../project/Scope.md).
> The current schema, including migrations `002` through `009`, is in [Database.dbml](../project/Database.dbml).

Practice saves automatically in five tables: `accounts`, `exercises`,
`practice_attempts`, `practice_steps`, and `practice_checks`. There is no
`exercise_versions` table or separate Save action. The schema is implemented by
[migration 001](../../server/migrations/001_create_practice_schema.sql).

## Saving flow

1. **Select an exercise:** create an account-owned attempt and copy the reviewed
   exercise's original equation. Commit before returning the attempt ID. An
   attempt with no steps is valid.
2. **Type:** keep unfinished text in the browser only.
3. **Press Enter:** save a new step revision, check it against the current
   preceding equation, save the result, update completion, and commit before
   acknowledging. Invalid and unsupported submissions are saved with feedback.
4. **Correct an earlier step and press Enter:** add a revision at that position;
   recheck affected later current steps and save their new results atomically.
5. **Return later:** load the last committed attempt, steps, and checks.

## Five tables

Every table has a `BIGINT GENERATED ALWAYS AS IDENTITY` primary key. Required
fields are `NOT NULL`; times are server-set `TIMESTAMPTZ` values.

| Table | Fields needed for v1 | Meaning |
| --- | --- | --- |
| `accounts` | `id`, `created_at` | Student identity; the accounts module handles authentication. |
| `exercises` | `id`, unique `exercise_key TEXT`, `equation_text TEXT`, nullable `reviewed_at`, nullable `retired_at` | Reviewed exercises available to select. Do not edit an equation after review; create a new exercise instead. |
| `practice_attempts` | `id`, `owner_id`, `exercise_id`, `original_equation TEXT`, `client_attempt_key UUID`, `state_version BIGINT`, `completed BOOLEAN`, `created_at`, `updated_at` | One selected exercise for a student. Version starts at 0 and increments on each successful Enter. |
| `practice_steps` | `id`, `attempt_id`, `position INTEGER`, `revision_number INTEGER`, `client_submission_key UUID`, `equation_text TEXT`, `submitted_at` | One submitted equation. A correction adds a row at the same position; the highest revision number is current. |
| `practice_checks` | `id`, `attempt_id`, `step_id`, nullable `predecessor_step_id`, `outcome TEXT`, `feedback TEXT`, `checked_at` | Result for an exact current/predecessor pair. Null predecessor means the copied original equation. The latest result for that pair is current. |

Positions start at 1 and remain contiguous; v1 has no delete or reorder
action. Old revisions and checks remain history. A result tied to an old
predecessor never appears as current feedback. Completion requires every
current transition to be valid and the final equation to be a supported answer
form.

## Keys and constraints

- Foreign keys connect attempts to accounts/exercises and steps to attempts.
  Give steps a unique `(attempt_id, id)` pair so composite foreign keys can
  require both referenced steps in a check to belong to its attempt. Use
  `ON DELETE RESTRICT` for student history.
- `UNIQUE(owner_id, client_attempt_key)` makes a retried selection return the
  same attempt. A new key starts a new attempt, even for the same exercise.
- `UNIQUE(attempt_id, client_submission_key)` prevents duplicate step rows on
  an Enter retry. Reusing a key with different content is a conflict.
- `UNIQUE(attempt_id, position, revision_number)` preserves correction order.
  Require positive positions/revisions and `state_version >= 0`.
- Index attempts by `(owner_id, updated_at DESC, id)`, steps by
  `(attempt_id, position, revision_number DESC)`, and checks by
  `(attempt_id, step_id, predecessor_step_id, id DESC)`.
- Only the server writes check outcomes: `valid`, `invalid`, `unsupported`, or
  `check_failed`. The service enforces adjacent predecessor positions, current
  path, and completion. These multi-row rules do not fit a row-level constraint.

## Transactions and retries

Creating an attempt and submitting a step are separate transactions. On Enter,
lock the owned attempt and first resolve any existing `client_submission_key`:
an identical retry confirms the saved submission and returns the latest
committed attempt state without inserting another revision, even if the attempt
version has advanced. Otherwise compare `expected_state_version`. A stale
version returns 409 rather than silently overwriting another device's work.
Save the step, its check, any rechecks of affected later steps, completion, and
the new version in one transaction. Return results only after commit.

If the transaction fails, no part of that Enter submission is saved. Keep the
text in the browser and retry with the same `client_submission_key`. If the
response was lost after commit, that key returns the latest committed attempt
state without inserting another revision. If the checker fails, save the step
with a `check_failed` result and leave completion false. Submitting the
equation again on Enter with a new submission key appends a new step revision
and checker result, and advances the attempt version.

The attempt's copied original equation does not change if catalog content
changes later.

## Example

| Action | Stored result |
| --- | --- |
| Select `2(x+3)=10` | One attempt, no steps. |
| Enter `2x+3=10` | Step 1 revision 1 and an `invalid` check. |
| Correct and Enter `2x+6=10` | Step 1 revision 2 and a `valid` check; revision 1 remains. |
| Enter `2x=4`, then `x=2` | Two more steps and checks; completion becomes true. |
| Revise step 1 again | Revision 3 and refreshed checks for later current steps; completion is reassessed. |
| Reload | Last committed attempt, revisions, and results return. |

Migrations and database tests belong to Phase 2 of the [implementation plan](../../plan/feature-practice-v1.md).
