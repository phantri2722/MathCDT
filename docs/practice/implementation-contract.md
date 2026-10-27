# Practice operation contract — v1

This contract implements the [five-table design](database-design.md). Every
operation takes the verified account from the server session, never from the
request body. `BIGINT` IDs and versions travel as decimal strings in JSON.

## Select exercise

`POST /practice/attempts` accepts `exercise_id` and a browser-generated
`client_attempt_key` UUID. The server confirms the exercise is reviewed and
available, copies its equation, and creates an empty owned attempt. After
commit it returns `id`, `original_equation`, `state_version: "0"`, and
`completed: false`. Retrying the same key returns that attempt. A new key
starts a new attempt; reopening existing work uses its attempt ID.

## Submit or revise on Enter

`POST /practice/attempts/{attempt_id}/steps` accepts `position`,
`equation_text` (at most 1024 characters), `client_submission_key` UUID, and `expected_state_version`.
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
feedback. A checker failure saves `check_failed`, blocks completion, and may
be retried for the same step/check pair without a duplicate step revision.

A repeated submission key with the same position and equation confirms that
submission and returns the latest committed attempt state without inserting a
new revision. Its returned version may be newer if other work was committed in
the meantime. The same key with changed content returns 409. A failed database
transaction gets no saved acknowledgement; the browser keeps the draft and
retries.

## Retry a failed check and resume

`POST /practice/attempts/{attempt_id}/checks` accepts `step_id` and
`expected_state_version` and rechecks only a step on the current path whose
current check is `check_failed`. It adds a newer result for the same
step/predecessor pair, updates completion, increments the version atomically,
and returns 201. A stale version, or a step that is off the current path or
not `check_failed`, returns 409.

`GET /practice/attempts/{attempt_id}` returns the copied original equation,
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
| Checker failure | Saved `check_failed` result; offer retry. |
| Database failure | No success acknowledgement; retry with the same key. |

The mathematical checker remains a separate deterministic module.
