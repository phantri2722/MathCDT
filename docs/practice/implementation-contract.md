# Practice operation contract — v1

> Historical component reference. For current checking, completion, and schema changes, see the [STACK migration notes](../math-checker/stack-migration.md) and [release scope](../project/Scope.md).

This contract implements the [five-table design](database-design.md). Every
operation takes the verified account from the server session, never from the
request body. `BIGINT` IDs and versions travel as decimal strings in JSON.

## List selectable exercises

`GET /api/v1/exercises` returns reviewed, non-retired exercises ordered by ID. Each
item contains `id`, `exercise_key`, `equation_text`, and progress for the
verified account: `has_attempt` and `completed`. An account with no attempt for
an exercise receives `false` for both progress fields.

## List saved attempts

`GET /api/v1/attempts` returns only the verified account's attempts, most recently
updated first. Each summary contains `id`, `exercise_id`, the copied
`original_equation`, `state_version`, and `completed`. An account with no
attempts receives an empty list.

## Select exercise

`POST /api/v1/attempts` accepts `exercise_id` and a browser-generated
`client_attempt_key` UUID. The server confirms the exercise is reviewed and
available, copies its equation, and creates an empty owned attempt. After
commit it returns `id`, `original_equation`, `state_version: "0"`, and
`completed: false`. Retrying the same key returns that attempt. A new key
starts a new attempt; reopening existing work uses its attempt ID.

## Submit or revise on Enter

`POST /api/v1/attempts/{attempt_id}/steps` accepts `position`,
`equation_text`, `client_submission_key` UUID, and `expected_state_version`.
The server assigns the next revision number. A new position must follow the
current path; a correction targets an existing position. The server chooses
the saved preceding equation; the browser cannot choose a predecessor or
provide an authoritative math result.

The server locks the attempt, resolves an identical prior submission key, then
rejects a stale version with 409, and atomically
saves the revision, its checker result, any refreshed checks for later current
steps, completion, and the next version. Return those committed results and
`state_version` with 201 only after commit. The browser applies a response only when
its submission key still matches the visible work.

Example Enter request for attempt `34`:

```json
{
  "position": 1,
  "equation_text": "2x+3=10",
  "client_submission_key": "d4c4ba38-39a7-43cf-aa9b-e73f7ed022ee",
  "expected_state_version": "0"
}
```

Compared with the attempt's `2(x+3)=10`, this saves an `invalid` check and
returns version `1`. Correcting the equation on Enter saves revision 2 at
position 1; revision 1 remains. Unsupported input is saved with `unsupported`
feedback. A checker failure saves `check_failed` and blocks completion. The
student may submit the equation again on Enter with a new submission key; that
submission creates a new revision and checker result.

A repeated submission key with the same position and equation confirms that
submission and returns the latest committed attempt state without inserting a
new revision. Its returned version may be newer if other work was committed in
the meantime. The same key with changed content returns 409. A failed database
transaction gets no saved acknowledgement; the browser keeps the draft and
retries.

## Resume an attempt

`GET /api/v1/attempts/{attempt_id}` returns the copied original equation,
all revisions and checks, derived current path, completion, and version for
the authenticated owner. Text typed without Enter remains a browser draft.

## Errors

| Condition | Behavior |
| --- | --- |
| Missing or unverified session | 401 or 403. |
| Unknown exercise or inaccessible attempt | 404 without exposing another account's work. |
| Invalid request or noncontiguous new position | 422; no write. |
| Stale version or reused key with changed content | 409; reload before submitting again. |
| Unsupported equation | Saved `unsupported` result; student may correct it. |
| Checker failure | Saved `check_failed` result; keep the step editable for another Enter submission. |
| Database failure | No success acknowledgement; retry with the same key. |

The mathematical checker remains a separate deterministic module.
## Adaptation evidence

Migration 007 adds the write state version to new practice checks. Submit and
retry save that version and any recognized error observation in the same
transaction as the check. The observation points to the exact check and reviewed
pattern revision. Adaptation reads current paths and uses historical revisions
to evaluate comparable checked work after published tutoring.
