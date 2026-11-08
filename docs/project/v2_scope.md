# MATHCDT V2 SCOPE — ADMIN AND TEACHER ACTORS

## Status and relationship to v1

This document adds two application roles beyond the student: **Teacher** and **Admin**. It extends, and does not rewrite, the v1 baseline in [v1_scope.md](v1_scope.md), [Behavioral_Requirements.md](Behavioral_Requirements.md), [Specifications.md](Specifications.md), and [Quality_Requirements.md](Quality_Requirements.md). All v1 student requirements continue to apply unless this document states otherwise. The HTTP contract is in [v2_api.md](v2_api.md).

New identifiers continue the existing series: BR31–BR38, SPEC25–SPEC29, QR20–QR23, DEC10–DEC13. Reserved IDs (BR24, BR26, BR27, SPEC24, QR19) are not reused.

**Release gate:** students' practice records must not be shown to Teacher or Admin accounts held by real people until DEC11 (consent for minors) is settled.

## Actors

| Actor | Who | Purpose in MathCDT |
| --- | --- | --- |
| **Student** | Any verified account (the default). | Practise, receive tutoring, and review own history, as in v1. |
| **Teacher** | A verified account given the teacher role by an Admin. | Publish and maintain exercises; follow students' practice. |
| **Admin** | A verified account given the admin role by the project operator outside the application. | Everything a Teacher can do, plus managing accounts. |

Each account has exactly one role. Teacher and Admin accounts keep every student capability for their own practice. Nobody can choose a role at registration.

**One class.** V2 treats the whole platform as a single class: every Teacher and Admin can follow every student. There are no class, membership, or join-code concepts.

## Goals

These extend Goals.md, which records student goals only.

| ID | Goal | Supporting goals |
| --- | --- | --- |
| **TG1** | As a teacher, I want to see where students struggle so that I can support them outside the application. | OG1; PG2, PG3 |
| **TG2** | As a teacher, I want to publish and correct exercises myself so that students have suitable practice. | OG1; PG3 |
| **AG1** | As an admin, I want to see and manage accounts, including who holds the teacher role and removing accounts. | PG5 |

Teachers extend reach (LI1) and supply the educator judgment that HYP03 and QR04 rely on. They do not change the student's control over help (PG4/UG4).

## Changes to v1 meaning

| v1 statement | v2 meaning |
| --- | --- |
| "Reviewed exercise bank" (v1 scope, BR01, SPEC01) | An exercise is reviewed when a Teacher or Admin account publishes it and it passes the automatic checks in SPEC26. There is no separate approval step. ASM05/ASM06 now rest on the judgment of the publishing teacher. |
| "Every foreign key uses ON DELETE RESTRICT" ([ERD_v1.mmd](ERD_v1.mmd)) | The account-ownership chain cascades on account deletion (SPEC29). `exercises.author_id` is set to null. All other foreign keys remain `RESTRICT`. |
| QR09: history not disclosed to another student | Still holds between students. Teachers and Admins may read practice records as defined in SPEC27 (QR20). |

## Deferred and excluded

| Capability | Boundary |
| --- | --- |
| Classes, memberships, join codes | Deferred. V2 is one platform-wide class. |
| Approval or review workflow for exercises | Excluded. Teachers publish directly. |
| Teacher/Admin access to tutoring conversations | Excluded. Tutoring stays owner-only. |
| Assigning exercises, deadlines, grading | Deferred. Teachers observe; they do not direct practice. |
| Restoring a deleted exercise; listing deleted exercises | Deferred. |
| Disabling an account (reversible); admins creating accounts | Deferred. Teachers register as students and are promoted. |
| Record of staff actions (who changed a role or deleted an account) | Deferred. Reconsider when more than one person holds the admin role. |
| Multiple roles per account, schools, organizations, messaging, analytics dashboards | Deferred or excluded. |

## Behavioral requirements

| ID | Behavioral requirement | Supporting goals |
| --- | --- | --- |
| **BR31** | A Teacher or Admin shall be able to publish an exercise; students shall be able to select it immediately. | TG2; PG3 |
| **BR32** | The author of an exercise, or an Admin, shall be able to correct its equation until a student first attempts it, and to delete it at any time. A deleted exercise shall no longer be offered for new practice, and students' existing attempts at it shall remain available. | TG2; PG5 |
| **BR33** | A Teacher or Admin shall be able to read any student's practice history: attempts, steps, checking results, and completion. They shall not be able to read tutoring conversations or attempts the student removed from their history, and shall not be able to change any student's work. | TG1; PG2, PG4 |
| **BR34** | Students shall be told, at registration and wherever their history is shown, that Teachers and Admins can read their practice history but not their tutoring conversations. | PG4, PG6 |
| **BR35** | An Admin shall be able to list and view all accounts. A Teacher shall be able to list and view student accounts. | TG1; AG1 |
| **BR36** | An Admin shall be able to give or remove the teacher role on any account that is not an admin account. | AG1 |
| **BR37** | An Admin shall be able to permanently delete any account that is neither an admin account nor their own, together with its practice and tutoring history. | AG1 |
| **BR38** | Actions restricted to a role shall be refused for accounts without that role, including direct API requests. | PG5; QR18 |

## Software contracts

**Common precondition:** every contract below requires the v1 verified-account session (SPEC16, SPEC22), plus the stated role, checked at the API on every request. Hiding controls in the browser is insufficient.

### SPEC25 — Roles and role changes

**State:** each account has `role` ∈ {`student`, `teacher`, `admin`}, defaulting to `student` for existing and newly registered accounts.

**Behavior:**
- An Admin may set `student` or `teacher` on an account whose current role is not `admin`.
- Setting the role an account already has changes nothing.
- An actual change invalidates every existing session of that account (v1 session epoch). A removed role therefore cannot be used again, and a new role takes effect at the next login.
- No application request can grant or remove `admin`. The operator sets the first and any later admin with a server-side script.
- The current account's role is returned with the session information so the browser can show the right controls. The server still enforces every rule.

### SPEC26 — Exercise authoring

**Create:** a Teacher or Admin supplies an `exercise_key` and an `equation_text`. The exercise is rejected unless all of these hold:
- The key is not blank and not already used by any exercise, including deleted ones.
- The equation passes v1 supported-domain validation (SPEC02).
- The equation is not already in a terminal form (SPEC05).

An accepted exercise is recorded with its author and a review time, and is immediately selectable.

**Edit:** only the author or an Admin may replace `equation_text`, and only while no attempt at the exercise exists, counting attempts students removed from their history. The same equation validation applies. The key never changes. Once an attempt exists, the correction is to delete the exercise and publish a new one, so that no student history shows an equation the student did not solve.

**Delete:** only the author or an Admin may delete. Deletion sets the retirement time and is not reversible in v2:
- The exercise leaves exercise selection and recommendations.
- Existing attempts keep their copied original equation (SPEC01) and remain viewable and resumable.
- Exercises are never removed from storage.

Exercises without an author, such as seeded ones or those whose author was deleted, can be edited or deleted only by an Admin.

### SPEC27 — Practice record read access

A Teacher or Admin may read another account's attempt list and individual attempts by naming that account as the owner. A student naming any owner, including themselves, is refused.

**Readable:** exactly what the owner sees in their own history (attempts, steps including removed-step markers, checking results, current path, completion). It excludes attempts the owner removed from their history.

**Not readable:**
- Tutoring exchanges. The tutoring API accepts no owner parameter.
- Recommendations.

**Read-only:** every write continues to act only on the session's own account.

**Accepted limitation:** the owner may be any account. A Teacher who names another Teacher's account sees that Teacher's own practice. The account listing in SPEC28 offers Teachers only student accounts. Restricting the owner to students is deferred.

### SPEC28 — Account listing and viewing

**Account summary:** identifier, email, role, whether the email is verified, and creation time. It never contains password hashes, session data, or tokens.

**Admin:** may list all accounts, filtered by role and by a case-insensitive email substring, and view any account.

**Teacher:** may list and view `student` accounts only:
- A listing request for another role is refused.
- Viewing a non-student account behaves as not found.

Listings are ordered by account identifier and returned in bounded pages with a total count.

### SPEC29 — Account deletion

An Admin deletes an account other than an `admin` account or their own. In one database transaction, the deletion removes:
- the account;
- every attempt it owns;
- those attempts' steps, checks, and tutoring exchanges.

Exercises the account authored remain, with no author. Either everything is removed or nothing is.

**Mechanism:** these foreign keys change from `RESTRICT` to `ON DELETE CASCADE`:

| Table | Foreign key | References |
| --- | --- | --- |
| `practice_attempts` | `owner_id` | `accounts` |
| `practice_steps` | `attempt_id` | `practice_attempts` |
| `practice_checks` | `(attempt_id, step_id)` | `practice_steps` |
| `practice_checks` | `(attempt_id, predecessor_step_id)` | `practice_steps` |
| `tutoring_exchanges` | `attempt_id` | `practice_attempts` |
| `tutoring_exchanges` | `(attempt_id, selected_step_id)` | `practice_steps` |
| `tutoring_exchanges` | `(attempt_id, selected_step_id, check_id)` | `practice_checks` |
| `tutoring_exchanges` | `(attempt_id, parent_exchange_id)` | `tutoring_exchanges` |

`practice_attempts.exercise_id` stays `RESTRICT`. Nothing else in the application hard-deletes these rows: attempts are hidden and steps are marked removed.

**Effects:**
- The deleted account's sessions stop resolving, because the account no longer exists.
- A tutoring generation already in progress for that account must fail without recreating any row.
- The email address can be registered again as a new, empty account.
- Deletion cannot be undone and is not separately recorded (see Deferred).

## Quality requirements

| ID | Quality requirement | Traceability | Proposed acceptance condition and verification |
| --- | --- | --- | --- |
| **QR20** | Practice records shall be readable only by their owner, Teachers, and Admins. Tutoring conversations and history-removed attempts shall be readable only by their owner. This extends QR09. | TG1; PG4, PG5; BR33, BR34, BR38 | As a student, request another account's attempts, including by naming an owner: refused. As a Teacher and as an Admin, read a student's attempts: returned, excluding hidden attempts. Request that student's tutoring exchanges: refused or not found. Use pre-role-change sessions and direct API calls. |
| **QR21** | Role-restricted operations shall be unusable without the role, and a removed role shall stop working at once. | AG1; BR35, BR36, BR38; SPEC25, SPEC28 | Call every v2 operation as student, teacher, and admin, and with sessions issued before a role change. Every call without the role is refused, and every pre-change session is rejected. Attempts to grant or remove `admin` through the API are refused. |
| **QR22** | Exercise changes shall not alter existing student work or publish content the checker cannot judge. | TG2; PG5; BR31, BR32; SPEC26 | Publish blank, duplicate-key, out-of-domain, and already-solved exercises: each is rejected. Edit an exercise after an attempt exists, including a hidden one: refused. Delete an exercise with in-progress and completed attempts: they remain viewable and resumable, and the exercise leaves selection and recommendations. A teacher editing or deleting another author's exercise is refused. |
| **QR23** | Account deletion shall remove all of the account's practice and tutoring data atomically and affect no other account. | AG1; PG5; BR37; SPEC29 | Delete an account that has attempts, removed steps, checks, and tutoring exchanges (including a pending one): no owned row remains, other accounts' rows are unchanged, and authored exercises remain with no author. Force a failure mid-deletion: nothing is removed. Deleting an admin account or oneself is refused. |

## Decisions

| ID | Decision | Status |
| --- | --- | --- |
| **DEC10** | Which student records Teachers and Admins may read. | **Decided (2026-11-08):** all practice records as in SPEC27, without tutoring or history-removed attempts. |
| **DEC11** | Consent for students who are minors: whether a parent or guardian must agree before Teachers and Admins can read records, and how agreement is recorded. | **Open — release gate.** Requires review against Vietnam's personal-data protection rules for children, such as Decree 13/2023/ND-CP and the Personal Data Protection Law in force from 2026. The BR34 notice alone is not consent. |
| **DEC12** | What deleting an account does. | **Decided (2026-11-08):** permanent cascade deletion as in SPEC29. |
| **DEC13** | Session parameters for Teacher and Admin accounts. | **Decided default:** reuse DEC09 unchanged. Revisit before real deployment. |

## Logical data changes

These changes are additive apart from the foreign-key behavior in SPEC29, and need no data migration: existing accounts become students and existing exercises have no author.

```mermaid
erDiagram
    accounts |o..o{ exercises : "author_id (nullable, ON DELETE SET NULL)"
    accounts ||..o{ practice_attempts : "owner_id (ON DELETE CASCADE)"

    accounts {
        text role "student, teacher, admin; default student"
    }

    exercises {
        bigint author_id FK "nullable; null for seeded or deleted authors"
    }
```

## Delivery order

1. **Docs:** this document and [v2_api.md](v2_api.md).
2. **Backend:**
   - One migration: role column, author column, foreign-key changes.
   - Roles and account endpoints in the `accounts` module.
   - Exercise authoring and the owner parameter in the `practice` module.
   - Integration tests for QR20–QR23.
3. **Web:**
   - Proxy allowlist.
   - Role in the session context.
   - Account, exercise-management, and student-history pages.
   - Registration notice (BR34).

No new backend module is introduced. Account data stays in `accounts`, and exercise and attempt data stays in `practice`, which already own those tables.
