# MATHCDT V2 API — ADMIN AND TEACHER

Proposed HTTP contract for [v2_scope.md](v2_scope.md). Paths below are relative to the proposed `/api/v2` prefix. The currently implemented `/api/v1` contract is in [openapi.yaml](../../openapi.yaml). V2 changes 8 endpoints: 6 are new and 2 existing ones gain a field or an optional parameter. No existing request or response loses a field, so the current web client keeps working unchanged.

## Conventions

These are the conventions the v1 API already uses:

- **Resources, not roles, in paths.** No path names a role (no `/admin/...`, `/teacher/...`); the role is read from the session and each operation checks it.
- **Ownership comes from the session,** except for the explicit `owner_id` read parameter in section 2.
- **Authentication:** the `mathcdt_session` cookie on every request, plus the `X-CSRF-Token` header on `POST`, `PATCH`, and `DELETE`.
- **Values:** identifiers are decimal strings in responses, and timestamps are ISO 8601. Error bodies are `{"detail": "<message>"}`.
- **`DELETE` on exercises is a soft delete,** matching `DELETE /attempts/{id}`.
- **Pagination:** only `GET /accounts` is paginated, because it is the only list with no natural upper bound. It returns `{"items": [...], "total": <int>}`. Existing lists remain plain arrays.

### Status codes

| Code | Meaning in this API |
| --- | --- |
| 401 | No session cookie. |
| 403 | The session is invalid or ended (existing), or the account's role does not allow the operation (new). |
| 404 | The resource does not exist, or the caller may not know it exists. |
| 409 | The resource exists, but its current state blocks the operation. |
| 422 | The request fields are invalid. |

### Who can call what

| Operation | Student | Teacher | Admin |
| --- | --- | --- | --- |
| `GET /auth/me` | ✓ | ✓ | ✓ |
| `GET /exercises` | ✓ | ✓ | ✓ |
| `POST /exercises` | 403 | ✓ | ✓ |
| `PATCH`, `DELETE /exercises/{id}` | 403 | own exercises only | ✓ |
| `GET /attempts[/{id}]` without `owner_id` | own attempts | own attempts | own attempts |
| `GET /attempts[/{id}]` with `owner_id` | 403 | ✓ | ✓ |
| `GET /accounts`, `GET /accounts/{id}` | 403 | students only | ✓ |
| `PATCH`, `DELETE /accounts/{id}` | 403 | 403 | ✓ (not admins, not self) |

## 1. Session

### `GET /auth/me` — changed

Adds `role` to the existing response.

```json
{ "account_id": "7", "email": "a@example.com", "csrf_token": "…", "role": "teacher" }
```

`role` is one of `student`, `teacher`, `admin`.

## 2. Practice records — `practice` module

### `GET /attempts` and `GET /attempts/{attempt_id}` — changed

Adds one optional query parameter.

| Parameter | Type | Rule |
| --- | --- | --- |
| `owner_id` | positive integer | Read this account's attempts instead of your own. Teacher and Admin only. |

- **Without `owner_id`:** behavior is identical to v1.
- **With `owner_id`:** the response is the same model as v1, `AttemptSummaryResponse[]` or `AttemptResponse`. Attempts the owner hid are excluded.

| Result | When |
| --- | --- |
| 200 | Teacher or Admin. An unknown `owner_id` returns `[]` for the list. |
| 403 | A student sends `owner_id`, even their own. |
| 404 | `GET /attempts/{attempt_id}?owner_id=…`: the attempt does not exist, is hidden, or belongs to a different owner. |

**Not changed:**
- `POST /attempts`, `POST /attempts/{id}/steps`, `POST /attempts/{id}/steps/remove-last`, and `DELETE /attempts/{id}` act only on the caller's own attempts and ignore `owner_id`.
- The tutoring endpoints under `/practice/attempts/{id}/tutoring/exchanges` stay owner-only, so Teachers and Admins cannot read tutoring.

## 3. Exercises — `practice` module

### Exercise object

`ExerciseResponse` gains `author_id`. All other fields are unchanged.

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string | |
| `exercise_key` | string | Unique and never changes. |
| `equation_text` | string | |
| `author_id` | string or null | Null for seeded exercises and deleted authors. |
| `has_attempt` | boolean | Whether the caller has attempted this exercise. |
| `completed` | boolean | Whether the caller has completed it. |

### `GET /exercises` — changed

Unchanged apart from `author_id`. It lists exercises that are not deleted, for every role. A Teacher's management page filters the list by `author_id`.

### `POST /exercises` — new

Teacher or Admin. Publishes an exercise immediately.

| Field | Type | Rule |
| --- | --- | --- |
| `exercise_key` | string | 1–100 characters, not blank, and unique across all exercises including deleted ones. |
| `equation_text` | string | At most 1024 characters. Must be supported by the checker and not already solved (SPEC26). |

| Result | When |
| --- | --- |
| 201 | Created. Returns `ExerciseResponse` with `has_attempt` and `completed` set to `false`. |
| 403 | The caller is a student. |
| 409 | `exercise_key` is already used. |
| 422 | Fields are invalid, the equation is outside the supported domain, or it is already solved. |

### `PATCH /exercises/{exercise_id}` — new

The exercise's author or an Admin. Replaces the equation.

| Field | Type | Rule |
| --- | --- | --- |
| `equation_text` | string | Same rules as `POST`. |

| Result | When |
| --- | --- |
| 200 | Updated. Returns `ExerciseResponse`. |
| 403 | The caller is a student, or a Teacher who is not the author. Exercises are listed to everyone, so a 404 would hide nothing. |
| 404 | The exercise does not exist or is deleted. |
| 409 | An attempt at the exercise exists, including a hidden one. Delete it and publish a new exercise instead. |
| 422 | Same rules as `POST`. |

### `DELETE /exercises/{exercise_id}` — new

The exercise's author or an Admin. Removes the exercise from selection and recommendations. Existing attempts stay viewable and resumable.

| Result | When |
| --- | --- |
| 204 | Deleted. |
| 403 | The caller is a student, or a Teacher who is not the author. |
| 404 | The exercise does not exist or is already deleted. |

## 4. Accounts — `accounts` module

`/auth` keeps authentication actions and the caller's own session (`/auth/me`). `/accounts` is the account resource used to manage other people's accounts.

### Account object

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string | |
| `email` | string | |
| `role` | string | `student`, `teacher`, or `admin`. |
| `verified` | boolean | Whether the email address is verified. |
| `created_at` | string | ISO 8601. |

The object never includes password hashes, session epochs, or tokens.

### `GET /accounts` — new

Admin, or Teacher with the restriction below. Returns a page of accounts ordered by `id`.

| Parameter | Type | Default | Rule |
| --- | --- | --- | --- |
| `role` | `student`, `teacher`, or `admin` | any | A Teacher may omit it or pass `student`. A Teacher always receives only students. |
| `q` | string, at most 254 characters | none | Case-insensitive substring of the email address. |
| `limit` | integer, 1–100 | 20 | Page size. |
| `offset` | integer, 0 or more | 0 | Number of accounts to skip. |

```json
{
  "items": [
    { "id": "7", "email": "a@example.com", "role": "student", "verified": true, "created_at": "2026-11-01T08:00:00Z" }
  ],
  "total": 1
}
```

| Result | When |
| --- | --- |
| 200 | |
| 403 | The caller is a student, or a Teacher passing `role=teacher` or `role=admin`. |
| 422 | A parameter is out of range. |

### `GET /accounts/{account_id}` — new

Admin, or Teacher for student accounts. Returns the account object.

| Result | When |
| --- | --- |
| 200 | |
| 403 | The caller is a student. |
| 404 | No such account, or a Teacher asking about an account that is not a student. |

### `PATCH /accounts/{account_id}` — new

Admin only. Changes an account's role.

| Field | Type | Rule |
| --- | --- | --- |
| `role` | `student` or `teacher` | `admin` is rejected with 422. |

Setting a different role logs the account out of every session. Setting the same role changes nothing.

| Result | When |
| --- | --- |
| 200 | Returns the account object. |
| 403 | The caller is not an Admin. |
| 404 | No such account. |
| 409 | The target is an admin account, including yourself. |
| 422 | `role` is missing or not `student` or `teacher`. |

### `DELETE /accounts/{account_id}` — new

Admin only. Permanently deletes the account and all its attempts, steps, checks, and tutoring exchanges in one transaction (SPEC29). Exercises it authored remain, with `author_id` set to null. This cannot be undone. The browser must ask for confirmation, for example by having the admin type the email address.

| Result | When |
| --- | --- |
| 204 | Deleted. |
| 403 | The caller is not an Admin. |
| 404 | No such account. |
| 409 | The target is an admin account, or yourself. |

## Server and proxy changes

**Server:** `server/src/app/main.py` adds `/accounts` to the paths that receive `Cache-Control: no-store`. `/attempts` and `/exercises` already do.

**Proxy:** the web proxy allowlist (`web/src/app/api/[...path]/route.ts`) needs these entries:

| Path | Methods |
| --- | --- |
| `exercises` | `GET`, `POST` |
| `exercises/{id}` | `PATCH`, `DELETE` |
| `accounts` | `GET` |
| `accounts/{id}` | `GET`, `PATCH`, `DELETE` |

It must also forward the query strings on `attempts`, `attempts/{id}`, and `accounts`.
