# MathCDT release scope

MathCDT provides Vietnamese step-by-step practice, contextual tutoring, and saved work. Teacher and Admin accounts support exercise authoring and staff operations. This page summarizes the current implementation and the release obligations that still need verification. See the [project brief](Product_Brief.md), [specifications](Specifications.md), and [quality requirements](Quality_Requirements.md).

## Current capabilities

| Area | Behavior on `main` |
| --- | --- |
| Student practice | Verified students select reviewed exercises, enter and revise steps, and resume saved attempts. MathLive handles entry, and KaTeX renders formulas. |
| Mathematics | STACK/Goemaxima checks supported solution paths over the reals for nine `problem_kind` values. Five check every step as an equivalence chain: `equation` (with optional `assume_pos`), `evaluate`, `expand`, `factor`, and `prime_factor`. Four check only the final answer: `derivative`, `integral`, `vector`, and `set`. Completion requires a valid path and STACK's terminal-form result. The exercise `statement` is display-only and trigonometric equations are unsupported. [Checker contract](Specifications.md#spec02--input-interpretation-and-supported-domain) |
| Tutoring | Gemini uses the selected work and saved checks to explain it. STACK verifies declared worked transformations before publication. |
| Follow-up practice | The recommender defaults to the first unattempted exercise in its configured order. Targeted and profile modes under SPEC13 use reviewed error, skill, and difficulty metadata and derive the learner model on read. Learner rollout awaits DEC03 review ([Adaptation](Adaptation.md)). |
| Teacher | Can preview and publish exercises and maintain exercises they authored. The API also supports listing student accounts and reading attempts by owner. |
| Admin | Has staff exercise capabilities and API access to account views, Teacher role assignment and removal, and deletion of eligible accounts. |

## Staff goals and behavioral requirements

| Goal | Intended outcome |
| --- | --- |
| TG1 | Teachers can review permitted practice records to identify where a student needs support. |
| TG2 | Teachers can publish and maintain appropriate exercises while preserving existing attempts. |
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

## Staff contracts and release gaps

| ID | Contract and current status |
| --- | --- |
| SPEC25 | Staff operations check the verified account and its role. Account role changes revoke prior sessions. |
| SPEC26 | Authoring checks the exercise key, the STACK syntax allowlist, and ownership. Existing attempts block equation edits. Retirement removes the exercise from new selection and preserves historical attempts. Preview may flag solved form, identity, or no-real-solution cases. **Open:** publication and editing do not enforce a successful mathematical preview. Enforce the release requirement to reject already-solved exercises at publication. Decide how identities and no-real-solution exercises can be completed or excluded. |
| SPEC27 | The staff attempt-read endpoint checks the caller's role and accepts an owner parameter. **Open:** the handler does not enforce DEC11 authorization or a Student-only target. Staff browsing should exclude hidden attempts and should not expose tutoring or permit edits to the student's work. |
| SPEC28 | Teachers can list and view Student accounts. Admins can list and view accounts across roles. |
| SPEC29 | Account deletion uses cascading persistence rules to remove owned practice and tutoring records. Exercises survive their author with the author reference cleared. Verify deletion, rollback, and handling of pending operations before release. |

| ID | Release verification |
| --- | --- |
| QR20 | Verify that the staff read gate, target restriction, record exclusions, and notices work for direct requests and visible workflows. |
| QR21 | Verify that unauthorized roles and sessions issued before a role change cannot perform staff actions. |
| QR22 | Verify rejection of unsupported or already-solved exercises, editing restrictions, and preservation of existing attempts after retirement. A preview warning alone does not establish publication enforcement. |
| QR23 | Verify atomic deletion, protected accounts, preservation of authored exercises, and rejection of late operations for the deleted account. |

**DEC11 remains a release gate.** Staff access to real student records requires a settled authorization decision and an enforced access check. Use test records to evaluate the staff workflow while the decision remains open.

Guest workflows and specialized dyscalculia support are outside the current release. See the [STACK migration notes](../math-checker/stack-migration.md) for infrastructure, stored syntax, and migration details.
