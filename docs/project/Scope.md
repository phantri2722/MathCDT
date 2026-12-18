# MathCDT release scope

MathCDT provides Vietnamese step-by-step practice, contextual tutoring, and saved work. Teacher and Admin accounts support exercise authoring and staff operations. This page summarizes the current implementation and the release obligations that still need verification. See the [project brief](Product_Brief.md), [specifications](Specifications.md), and [quality requirements](Quality_Requirements.md).

## Current capabilities

| Area | Behavior on `main` |
| --- | --- |
| Student practice | Verified students select reviewed exercises, enter and revise steps, and resume saved attempts. MathLive handles entry, and KaTeX renders formulas. |
| Mathematics | STACK/Goemaxima checks supported solution paths over the reals for nine `problem_kind` values. Five check every step as an equivalence chain: `equation` (with optional `assume_pos`), `evaluate`, `expand`, `factor`, and `prime_factor`. Four check only the final answer: `derivative`, `integral`, `vector`, and `set`. Completion requires a valid path and STACK's terminal-form result. The exercise `statement` is display-only and trigonometric equations are unsupported. [Checker contract](Specifications.md#spec02--input-interpretation-and-supported-domain) |
| Tutoring | Gemini uses the selected work and saved checks to explain it. STACK verifies declared worked transformations before publication. |
| Follow-up practice | The recommender defaults to the first unattempted exercise in its configured order. Targeted and profile modes under SPEC13 use reviewed error, skill, and difficulty metadata and derive the learner model on read. Learner rollout awaits DEC03 review ([Adaptation](Adaptation.md)). |
| Teacher | Uses a dedicated `/teacher` workspace to preview and publish exercises (with optional skill/difficulty metadata and `public` or `assigned` visibility), use single-item AI authoring (`ai-generate`, `ai-classify`) and the `"Giao bài AI"` batch workflow (`ai-plan-batch`, `ai-generate-batch`, `ai-refine-batch`, `assignments/batch`) producing reviewable client drafts before atomic publication, maintain authored exercises, manually create or select exercises to assign to verified students with notes and due dates, track assignment completion, and inspect student attempts read-only. |
| Admin | Has staff exercise capabilities and API access to account views, Teacher role assignment and removal, and deletion of eligible accounts. |

## Staff goals and behavioral requirements

| Goal | Intended outcome |
| --- | --- |
| TG1 | Teachers can review permitted practice records to identify where a student needs support. |
| TG2 | Teachers can publish and maintain appropriate exercises while preserving existing attempts. |
| TG3 | Teachers can manually create or select exercises, assign them to specific students with notes and due dates, and track completion. |
| AG1 | Admins can manage accounts and Teacher roles. |

| ID | Release behavior |
| --- | --- |
| BR31 | Teachers and Admins can publish eligible exercises for students to select. |
| BR32 | An exercise author or Admin can correct its equation before any attempt and retire it while preserving existing attempts. |
| BR33 | Authorized staff can read eligible student practice records. Records removed from visible history and tutoring conversations remain private. |
| BR34 | Registration and student history disclose which records authorized staff can read. |
| BR35 | Teachers can view Student accounts. Admins can view accounts across all roles. |
| BR36 | Admins can grant or remove the Teacher role on non-Admin accounts. |
| BR37 | Admins can permanently delete an eligible account other than their own or another Admin account, along with its owned practice and tutoring records. |
| BR38 | The server refuses actions outside the caller's role. |
| BR39 | Teachers and Admins can create private (`assigned`) or shared (`public`) exercises, assign exercises to verified Student accounts with optional notes and due dates, track completion status, and revoke assignments while preserving existing attempts. |

## Staff contracts and release gaps

| ID | Contract and current status |
| --- | --- |
| SPEC25 | Staff operations check the verified account and its role. Account role changes revoke prior sessions. |
| SPEC26 | Authoring checks the exercise key (or generates one when omitted), the STACK syntax allowlist, visibility (`public` or `assigned`), optional skill/difficulty metadata, and ownership. Existing attempts block equation edits. Retirement removes the exercise from new selection and preserves historical attempts. Publication and editing reject already-solved forms (`x=4`, etc.). Preview may flag solved form, identity, or no-real-solution cases; identities and no-real-solution cases remain preview warnings. Optional AI authoring endpoints (`POST /api/v1/exercises/ai-generate`, `POST /api/v1/exercises/ai-classify`) require Teacher/Admin role, sanitize returned metadata (`assume_pos` allowed only for `equation`, `primary_skill_key` restricted to reviewed skills, `difficulty_rank` clamped to `1..5`), run STACK preview (retrying generation once with STACK feedback if invalid or already solved), and return drafts without auto-publishing. |
| SPEC27 | The staff attempt-read endpoint checks the caller's role, accepts an owner parameter, and enforces a Student-only target for Teachers. Staff browsing excludes hidden attempts, never exposes tutoring conversations, and does not permit edits to student work. Registration and student history disclose what staff can view (`BR34`). |
| SPEC28 | Teachers can list and view Student accounts. Admins can list and view accounts across roles. |
| SPEC29 | Account deletion uses cascading persistence rules to remove owned practice and tutoring records. Exercises survive their author with the author reference cleared. Verify deletion, rollback, and handling of pending operations before release. |
| SPEC30 | Targeted assignments (`exercise_assignments`) bind an exercise to verified `student` accounts with optional teacher `note` and `due_at`. Private (`assigned`) exercises are visible only to assigned students, the authoring teacher, and admins; revoking (`revoked_at`) hides the assignment from active lists and blocks new attempts on private exercises while preserving existing attempts. Students see assigned exercises in a dedicated "Bài giảng viên giao" section on `/exercises`, independent of adaptive recommendations. Batch AI planning, generation, chat refinement, and idempotent publishing (`ai-plan-batch`, `ai-generate-batch`, `ai-refine-batch`, `assignments/batch`) are specified in [Specifications](Specifications.md#staff-ai-authoring-and-batch-assignment-contracts). |

| ID | Release verification |
| --- | --- |
| QR20 | Verify that the staff read gate, target restriction, record exclusions, and notices work for direct requests and visible workflows. |
| QR21 | Verify that unauthorized roles and sessions issued before a role change cannot perform staff actions. |
| QR22 | Verify rejection of unsupported or already-solved exercises, editing restrictions, and preservation of existing attempts after retirement. A preview warning alone does not establish publication enforcement. |
| QR23 | Verify atomic deletion, protected accounts, preservation of authored exercises, and rejection of late operations for the deleted account. |
| QR24 | Verify cross-student isolation for `assigned` exercises, verified Student-only assignment targets, preservation of existing attempts after revocation, and visibility of assigned exercises in the student UI. |

**DEC11 remains a release gate for production.** For the current release/demo, teachers have demo-wide read and assignment access to verified Student accounts; narrowing access to specific class rosters remains a follow-up phase. Use test records to evaluate the staff workflow while production roster scoping is pending.

Guest workflows and specialized dyscalculia support are outside the current release. See the [STACK migration notes](../math-checker/stack-migration.md) for infrastructure, stored syntax, and migration details.
