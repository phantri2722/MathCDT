# MathCDT Software Specifications and Requirements Argument

## Representations and proposed defaults

Names in backticks are logical fields or events, not a database schema or a selected API format. A conforming implementation may represent them differently while preserving the contracts.

- An `attempt` associates a trusted account owner, reviewed `exercise_key`, original equation, ordered steps/revisions, checking feedback, tutoring exchanges, and assistance evidence. `learner_key` denotes that account owner; an email address is not the owner key. Every attempt belongs to the authenticated account from creation.
- An account has an email address, a password verifier, and an email-verification state. An authenticated session refers to that account. Neither session evidence nor account credentials may be supplied to the LLM.
- A `step` retains entered text, parsed equation when available, and a revision identity. A checking result refers to an exact predecessor/current revision pair, not just a position in a list.
- Checking outcomes are `valid`, `invalid`, `unsupported`, or `check_failed`; pending and superseded results are separately identified as not current judgments.
- A tutoring request binds the selected step/revision, question, optional reasoning, requested presentation, and assistance permission. Relevant prior evidence is optional and its absence is explicit.
- The first tutor uses Google's hosted Gemini API with `gemini-2.5-flash`, replacing the earlier open-source-model shortlist. Generation is text-only; training, fine-tuning, local inference, and multi-model routing are outside this slice. Current experiments use a free-tier project subject to its access/quota; the model ID alone does not establish free billing.
- The versioned [tutoring assistance policy](../tutoring/assistance-policy.md) defines `concept`, `hint`, `worked_step`, and `full_solution`. A request for an analogous example is separate from permission to reveal the current exercise's solution. These are documented contracts, not claims of implemented or perfect disclosure enforcement.

## Software contracts

**Common learning-access precondition:** exercise selection, attempt creation/read/write, checking, tutoring, recommendations, and history/save/resume requests require a valid authenticated session for an account with verified email under SPEC16/SPEC22. Enforce this at the API, including direct requests; hiding controls is insufficient. Registration, verification/resend, login, and password recovery remain accessible without prior login under SPEC21/SPEC23. Internal mathematics/tutoring modules receive only authorized practice requests. Guest access is outside release scope. Staff practice-record access follows SPEC27 in the [release scope](Scope.md).

### SPEC01 — Exercise selection and attempts

**Input:** request to list or select a reviewed `exercise_key` under the current `learner_key`.

**Output/state:** return selectable reviewed exercises with their statements; selection creates or opens an attempt containing that exercise's original equation. Only exercises whose equations pass supported-domain validation are selectable; a bank/domain mismatch is a content-configuration problem, not a student error. Reject missing or unreviewed keys with an explanatory result. Selection does not depend on accepting a recommendation or using tutoring. Content review status is enforced by software; source mathematics and metadata have the external dependencies in ASM05 and ASM06.

Exercise listing/selection requires verified-account login. Selection creates or opens only an account-owned attempt; a missing, expired, or unverified session returns an access limitation with the applicable login/verification action under SPEC16/SPEC22.

### SPEC02 — Input interpretation and supported domain

**Input:** a teacher-authored problem, or entered student step text.

**Output:** preserve the original text. A problem is accepted only if it passes the allowlist below; otherwise authoring is rejected with a machine-readable reason (for example `implicit_multiplication`) and a message. A student step is checked as one bounded line; a step that fails the bounds below, or that STACK reports as not gradable, returns `unsupported` with its limitation. Show the interpretation with the submitted work (the web client renders Maxima syntax as KaTeX) so transcription can be corrected. A runtime failure (STACK unconfigured, unreachable, busy, timed out, or returning a malformed response) produces `check_failed`, not a mathematical judgment.

**Supported domain (`stack_v1`):** real-valued problems in `x` and optionally `y`: linear and quadratic equations, equations with `x` in a denominator, `sqrt` of constant expressions, `abs`, inequalities (`<`, `>`, `<=`, `>=`), and `and`/`or` combinations of relations such as a two-equation linear system. `server/src/modules/mathematics/stack_v1.py` is the authoritative definition; the limits below summarize it.

- **Problem allowlist (teacher text):** at most 200 characters; numbers of at most 6 digits; only `x`, `y`, `sqrt`, `abs`, `and`, `or`, `+ - * / ^`, parentheses, and relations; multiplication must be written with `*` (`2x` and `2(x+3)` are rejected); integer exponents 0–10, no chained powers, at most 6 powers; no `sqrt` of an expression containing a variable; no division by a literal zero; exactly one relation per clause; at least one variable.
- **Student step bounds:** one line of at most 1,024 characters; only `x`, `y`, `sqrt`, `abs`, `and`, `or`; no `%`, `!`, or `**`; powers at most 10 and nested at most 2 levels; numbers of at most 20 digits; at most 50 steps per check. STACK is configured with `insertstars`, so a missing `*` in a student line is inserted by the checker rather than rejected.
- Floating-point approximation is not used for judgments; interpretation and comparison are performed by STACK/Maxima.

Mapping the allowlist and the student bounds faithfully onto what STACK evaluates is an internal correctness obligation, not ASM01. ASM01 supplies the different bridge from entered notation to the student's intended work.

### SPEC03 — Mathematical checking

**Input:** the original problem, the prior steps, and the proposed current step. The chain from the original equation through the current step is sent to STACK in one request.

**Output:** STACK's `EquivFirst` answer test with `assume_real` decides whether every line of the chain is equivalent to its predecessor over the reals, that is, has the same solution set. `valid` means the chain is equivalent; `invalid` means it is not. An input outside the bounds of SPEC02, or one STACK reports as not gradable, returns `unsupported`. A technical failure returns `check_failed`. Neither is converted to `invalid` or `valid`. A `check_failed` step is kept and can be re-checked through the retry-check operation.

The check also reports whether the last line is a terminal form (SPEC05). The result is stored per step with its predecessor step, so it still refers to an exact step/predecessor pair even though STACK evaluates the chain.

Solution-set semantics are delegated to the pinned STACK and Goemaxima images (`compose.yaml`, tag `2026062900-latest`); this repository does not re-prove them. Requests use an 8-second timeout and at most `STACK_MAX_CONCURRENCY` (default 10) concurrent checks; a busy or timed-out checker yields `check_failed`. Equivalence does not establish that a student understands the operation or justify a specific claimed rule; SPEC04 and SPEC08 cover the explanation. Correctness across the domain requires reviewed fixtures for each supported problem class and for the allowlist boundaries, not just a few example tests.

### SPEC04 — Checking feedback and recognized errors

**Input:** checking outcome, its exact step/revision pair, and any matching reviewed transformation-error pattern.

**Output:** a Vietnamese feedback item attached to that transition, with separate wording for mathematical validity, invalidity, unsupported input, and inability to check. Emit a specific error explanation only when a reviewed pattern applies; otherwise describe the failed equivalence without inventing a misconception. Examples and scope guidance come from the declared input policy. A pattern identifies an observed transformation issue, not a fixed student ability. Mathematics in reviewed patterns and explanations depends on ASM05. In the current implementation feedback is a fixed Vietnamese message per outcome (`stack_feedback`); no reviewed error-pattern catalogue exists, so no specific misconception explanation is emitted yet.

### SPEC05 — Revision, result freshness, and completion

**Input:** a step edit or returned checking result.

**State/output:** retain the revision history, replace the current revision, and mark dependent checking results superseded until rechecked. Apply a returned result as current only if its predecessor and step revision still match. A locally valid step after an invalid step does not validate the entire path.

Completion requires a current path in which every check is `valid` and the last step is terminal (`practice_checks.is_terminal`, evaluated by `evaluate_path`). STACK decides terminal form only after the chain is valid: each clause of the last line, split on `and`/`or`, must be a relation with one variable alone on one side and a real constant on the other (no complex, infinite, or undefined value). This covers singleton solutions, inequality solutions such as `x <= 2`, and systems such as `x = 3 and y = 2`. In a teacher preview, a problem already in solved form or true for every value is reported as unsuitable (`already_solved`, `identity`). Never infer completion from an answer-shaped string alone. Editing a completed path triggers reassessment and may remove current completion status; prior delivered assistance is retained.

### SPEC06 — Tutoring context

**Input:** a tutoring request bound to an owned attempt and current saved step/revision, or an explicit selection of its original equation.

**Output:** assemble context containing the question, optional student reasoning, original equation, selected work, relevant preceding work, current checking outcomes, assistance permission, requested presentation, relevant exchanges, and available learner-specific practice evidence. Only the current learner's records are eligible. Explicitly distinguish missing evidence from evidence of success or difficulty.

Use only history authorized for the current account. Never include email addresses, passwords, session credentials, verification links, or recovery tokens in tutoring context.

Current work and explicit student corrections take precedence over older interpretations. If the API context limit requires omission, preserve the current request, selected work, checking state, and permission first; identify omitted history rather than inventing a summary or pretending the context is complete. This contract supplies information; it does not establish that the resulting text meets SPEC08.

The [v1 operation contract](../tutoring/implementation-contract.md) binds these fields to the current database: original equation from the attempt, selected revision from practice steps, and predecessor/outcome/feedback from the exact current check. The browser supplies the selection, question, optional reasoning, help level, presentation, parent exchange, expected practice version, and request key; it cannot supply authoritative checking results or arbitrary model history. Published parent exchanges must belong to the same attempt. An ID-only context manifest records the immutable sources and omissions; the model receives the bounded pedagogical context, not credentials or database access. Cross-attempt personalization is not loaded in this first slice and is explicitly unavailable, rather than inferred as success or difficulty.

### SPEC07 — API requests and response binding

**Input:** context from SPEC06 and the selected provider/model configuration.

**Output/state:** issue an API request bound to the attempt, question, selected revision, and request identity. Treat the response as a candidate, not an authoritative checking result or authorization to reveal more help. Retain the configuration/version identity where available for evaluation.

Malformed, failed, or timed-out responses go to SPEC17. A response to superseded work must not be inserted as advice about the current revision: suppress it or attach it only to explicitly identified historical work. Successful candidates pass through the response, permission, and mathematical publication contracts before being shown. No model response can alter stored checking outcomes or select another student's records.

The v1 request is reserved in a short transaction, generated without an open database transaction, and conditionally finalized after session and practice-version checks. No automatic provider retry or model fallback occurs. Same-key replay returns committed state without a second generation; an expired pending request cannot publish a late result. Exact states, time bounds, HTTP behavior, and explicit retry semantics are defined in the operation contract.

### SPEC08 — Tutoring response content contract

**Input:** the bounded question/context, requested presentation, and permission from SPEC06.

**Required output properties:** the Vietnamese response addresses that question and selected work; explains the relevant mathematical rule when asked; adjusts its explanation to the request and supplied evidence; respects the supplied assistance permission; remains consistent across follow-ups; and distinguishes evidence from tentative interpretation. Do not infer student history or ability beyond the provided evidence.

These are semantic postconditions on output text, linked to MG1–MG7. Prompt instructions express them but do not prove that an arbitrary API output satisfies them. SPEC19 supplies evaluation evidence; GAP02–GAP04 identify the unclosed obligations. No live human reviewer, infallible semantic validator, or always-correct LLM is presumed. Reliable reviewed content may be used where a matching reviewed response exists, without claiming coverage of every possible question.

### SPEC09 — Clarification, presentation requests, and corrections

**Input:** an ambiguous request, a request for simpler/different/example-based presentation, or an explicit correction to a proposed interpretation.

**Output/state:** record the presentation request or correction against the active discussion. Where an interpretation or requested permission is unresolved, return a clarification request instead of committing to it. After clarification, build subsequent context from the corrected interpretation. Inferred difficulties are represented as tentative observations; the student can reject them. A language model's failure to recognize ambiguity or its unsupported prose assertions remain content-contract failures, not external assumptions.

### SPEC10 — Assistance permissions

**Input:** an explicit assistance choice or an unambiguous request tied to an attempt/question.

**Output/state:** apply a versioned assistance policy. Conceptual explanations and hints do not authorize a worked current step or full current solution. Only the corresponding explicit request grants that permission for its request and context; an earlier full-solution request does not authorize unsolicited disclosure in a later request or another exercise. An unclear request triggers clarification. Declining tutoring or selecting a different exercise is always available.

Record which permission was given and which assistance was actually published. A failed request is not delivered help. Another example may use a different supported equation, but must not silently disclose the current solution beyond permission. Detecting all indirect answer disclosure in unrestricted prose is an unresolved assurance issue under GAP03; having an assistance-mode field alone is insufficient.

Policy `tutoring-v1` makes permission per request. Concept/hint help may discuss submitted equations but may not introduce the current solution or a new current-problem transformation. Worked-step help shows exactly one verified transformation: from a valid selected step, or from its valid predecessor to correct an invalid selected step. If an earlier prefix is not valid or the selected check is unsupported/failed, clarify instead of continuing an unverified path. A full solution starts from the original equation. Analogous worked examples are allowed only with the `example` presentation and concept/hint levels, with a supported different solution set; this structural rule does not prove absence of indirect disclosure.

### SPEC11 — Publication of worked mathematics

**Input:** a candidate response containing proposed worked transformations for the current problem or an example.

**Proposed output contract:** represent worked transformations as identifiable predecessor/next-equation blocks with a declared problem root. Check each block under SPEC02 and SPEC03 and require a connected valid sequence from the relevant root. Use only results matching those exact blocks. Check assistance permission under SPEC10. Reject the candidate worked sequence if a transformation is invalid, unsupported, fails, or is unrelated to its claimed root; output a limitation/retry or available reviewed alternative instead. Raw API text cannot bypass this publication path.

All worked mathematics presented as correct must be covered, including worked mathematics embedded in prose. A structured format for declared blocks does not prove that free text contains no additional worked transformation. Complete coverage and trustworthy prose validation remain obligations under GAP02. Do not describe a whole response as mathematically verified merely because its declared equation blocks passed. The checker also does not establish that a narrated rule explains the equivalence.

The first implementation contract uses a bounded JSON candidate containing a message and at most one declared current/example sequence. Its root is validated against server-derived context and its consecutive equations are checked exactly; full solutions must reach a valid terminal form. The [assistance policy](../tutoring/assistance-policy.md) specifies these format checks and their limits. A rejected sequence rejects the whole candidate, not just its equation list. Semantic prose/disclosure assurance remains open; Phase 1 documentation does not close GAP02/GAP03.

### SPEC12 — Practice and assistance evidence

**Input:** exercise selection, entered/revised work, current checking results, published tutoring, and completion/reopening events.

**Output/state:** associate the history with its learner and attempt, preserving the work revisions, results, recognized error observations, exchanges, permission, assistance actually published, and completion status. Resuming or revising does not erase earlier assistance. Count ordinary checking feedback separately from tutoring. A request that failed before publication is not assistance received.

Associate evidence with the authenticated account from attempt creation and retain it durably only after the corresponding save commits. Neither logout nor resumption changes the owner or erases earlier assistance evidence.

Define `completed_without_tutoring` only from completion plus absence of delivered MathCDT tutoring in that attempt. Do not rename it `mastered`, `understood`, or `fully_unaided`. Publication records show that help was made available, not that the learner read or understood it; external help is unobserved.

The [v1 database design](../tutoring/database-design.md) adds one `tutoring_exchanges` table to the existing five practice tables. Each row binds a question and its request status to an attempt, selected revision/check, optional published parent, requested permission, and any committed published response. Published clarification-only messages and service notices do not count as tutoring assistance; actual explanations, hints, examples, worked steps, and solutions do. Failed, pending, rejected, or stale candidates are not published help. Revision edits retain earlier published assistance; a derived assistance flag does not alter the practice checker's completion judgment.

### SPEC13 — Recommendations

**Input:** eligible reviewed exercises, reviewed skill/difficulty metadata, and existing practice evidence.

**Proposed rule-based output:** recommend a different reviewed exercise addressing a recognized difficulty in the latest relevant attempt; if completion required tutoring, prefer comparable practice on that skill; otherwise use the reviewed progression ordering without claiming mastery. With no relevant history or matching candidate, offer the reviewed starting/fallback selection and identify the lack of personalization evidence. Ties use a documented stable ordering. This policy requires review under DEC03.

Attach an explanation derived from the selected rule and actual evidence references. Reject fabricated or cross-learner references. Recommendations do not prevent selecting another bank exercise. Correct rule execution depends on the semantic metadata bridge in ASM06; actual educational benefit remains HYP03.

### SPEC14 — Student choice and practice without tutoring

**Input:** an alternative exercise choice, a decision to continue, or no tutoring request.

**Output/state:** honor any eligible selected exercise independently of recommendations. Permit entry, checking, and revision without a tutoring request. Do not automatically escalate to a worked step or solution because of an error count, elapsed time, or a declined hint. Ordinary requested checking feedback remains available and is recorded distinctly.

### SPEC15 — Save, restore, and acknowledgement

**Input:** an attempt change/save or a review/resume request under its authorized learner identity.

**Output/state:** save a consistent revision of the exercise, current and historical work, feedback, tutoring, assistance evidence, and completion state. Acknowledge durable saving only after the persistence operation confirms commitment. On failure, retain the current working state where the application remains running, report that it is not confirmed saved, and offer retry.

Save/review/resume requires a valid verified-account session. A later authenticated session on the same or another device can resume work acknowledged as retained for that account. Unacknowledged client edits remain drafts, not separately owned temporary attempts.

Restore the acknowledged revision without mixing step versions and checking outcomes. Mark any result whose dependency revision does not match as superseded. Recovery after closing or losing the client is limited to acknowledged saved work and the declared storage fault model in ASM08; surviving unsaved edits through a tutoring outage is handled separately by SPEC17.

### SPEC16 — Record ownership and identity binding

**Input:** a request for exercise access, attempt creation/read/write, checking, tutoring context, recommendations, or history/save/resume.

**Output/state:** resolve a valid authenticated account with verified email through SPEC21–SPEC22 before any learning operation. Reject missing, expired, or unverified sessions with the applicable login/verification/retry action. Keep registration, verification/resend, login, and recovery reachable without already being authenticated. Check record ownership on every operation; create each attempt under the current account and limit access to that account's records except for the staff read operations defined in SPEC27. Do not trust a learner key supplied by the LLM or an unchecked client parameter. Clear or isolate prior context when accounts change, including pending responses and client caches. The API model has no authority to retrieve records.

DEC04 selects required email/password accounts, email verification/recovery, and session-only login without "Remember me". Isolation between software accounts still depends on implementation. ASM04 supplies the bridge to the real student; shared credentials cannot distinguish two people using them indistinguishably. No identity vendor, email service, database, or detailed login layout is selected here; account-security parameters remain DEC09.

### SPEC17 — Failure and late-result handling

**Input:** timeout, transport/service error, invalid response format, failed mathematical checking, or failed persistence.

**Output/state:** return the appropriate unavailable/limitation result, retain editable work in the running application, and offer retry or an applicable reviewed alternative. Tutoring failure does not change mathematical judgments or block independent entry/revision/checking when those services remain available. Checking failure does not become a mathematical judgment. Persistence failure does not become a successful save.

Use bounded request deadlines from the selected operating policy. Match retries/results to request and revision identities so late responses cannot overwrite current work or duplicate delivered-assistance evidence. Fault behavior must be tested; permanent loss of all services or a destroyed client is not covered by an assumption of continued availability.

Report verification/recovery delivery-request failure without claiming mailbox receipt; resend is subject to SPEC21/SPEC23 controls. Email delivery failure does not invalidate a previously valid authenticated session, but a student who cannot verify or recover an account may be unable to reach practice. Loss/expiry of account access clears private displays and requires fresh login; do not bypass verification or ownership to provide continued access. Retained account work remains resumable after successful login within SPEC15's save/recovery limits.

### SPEC18 — Input/output presentation and controls

**Input:** selected exercise/step, current work, feedback, pending/saved/failed outcomes, and student actions.

**Output/interaction:** render the original and current equations, preserve entered work, identify the affected step, show textual outcome and limitation labels, and provide the available check/revise/ask/clarify/help-choice/review/resume actions. Display the scope/input examples and interpreted input where relevant. Label the discussion's selected step so target changes are visible.

All core actions must be reachable and operable through keyboard events, focus must be visible, and checking states must remain distinguishable without color. Use Vietnamese interface and assistance text for the supported workflow. This is a testable presentation contract; comprehensibility and task success for actual students additionally require assessment under SPEC19 and the audience bridge ASM03/ASM07.

Provide Vietnamese registration, verification/resend, login, forgot-password/reset, and visible logout controls. Show the current account and verification/access status, distinguish unsaved edits from acknowledged saved work, and explain that email access is needed for verification and recovery. Show account-entry/recovery actions before login; show learning actions only after verified-account login while enforcing the same boundary at the API. Apply keyboard/focus/text-status obligations to these controls as well.

### SPEC19 — Quality parameters and evaluation evidence

**Input:** the configured system and a versioned acceptance profile containing mathematical fixtures, supported notation, assistance rules, audience/task conditions, response rubrics and thresholds, model/prompt/configuration identity, deployment/fault conditions, and the account-access/email policy parameters from DEC09.

**Output:** an assessment record for each relevant QR with the sample, configuration, reviewed expectations, observations, pass/fail counts, failures, repeated-run variability, and unresolved conditions. Missing required profile values produce `not_assessable`, not `passed`. A reviewed acceptance sample for QR10 permits no materially incorrect mathematical reasoning; this is a sample gate, not a universal production guarantee.

Test the software contracts directly, including wrong/missing/late model responses, stale revisions, saved-state recovery, account changes, unauthenticated/unverified learning requests, verification/password recovery, and logout/expiry. Include email failure/delay and link replay scenarios. Independently review generated language and observe representative learner tasks. Record reviewer disagreement and its resolution. Sample evaluation does not prove all future output postconditions or causally establish learning; preserve HYP01–HYP04 as empirical questions.

### SPEC20 — Response-time measurement

**Input:** checking/tutoring request events and corresponding complete usable response events under the declared workload and environment.

**Output:** measure elapsed time using a consistent client-side monotonic clock from submission to complete usable response. Report checking and tutoring separately, with failures/timeouts explicitly counted as not meeting the usable-response objective. Report the 90th-percentile usable-response latency together with the total request count, completed-response count, failure fraction, and fraction meeting the agreed time bound; do not hide failures by reporting only successful latency.

If the time bounds, acceptable failure fraction, workload, output-size policy, or environment are absent, QR06 remains unassessable. The application must enforce configured deadlines and failure behavior, but cannot make an external provider satisfy an unestablished latency bound. ASM09/ASM10 and DEC05/DEC08 constrain any resulting claim.

### SPEC21 — Registration, email verification, and login

**Input:** registration email/password, verification or resend action, or login credentials.

**Output/state:** validate registration input under the documented email/password policy, create an unverified account, and request delivery of a purpose-bound verification link to that email. Enforce uniqueness under the selected email-comparison policy; duplicate/concurrent registration must not attach a student to an existing account. Store a password verifier using an established password-hashing mechanism, never a retrievable plaintext password. Transport credentials through protected application channels and exclude them from logs and LLM context.

Use an unpredictable, securely stored verification token bound to the account and purpose. Verify email only after validating that it is unexpired and unconsumed; consume it on success. Opening a link does not automatically authenticate a practice session. Login requires a verified email and correct password and creates a fresh authenticated session under SPEC22. Invalid credentials and account-existence cases must not disclose whether an email is registered; valid credentials for an unverified account can direct its student to verification/resend. An unverified account cannot access exercises, practice, checking, tutoring, recommendations, or personal history; it can use verification/resend and other account-entry actions.

Limit registration, verification, resend, and login attempts under DEC09. Email-service acceptance is not proof of delivery or verification. Report pending/failure states accurately and provide a safe resend path. Completing verification on another device does not authenticate either device; normal login is still required.

### SPEC22 — Sessions, switching, and logout

**Input:** login success, an account or learning request, logout, session expiry, or a password-reset revocation.

**Output/state:** bind learning requests to a server-validated authenticated account session with verified email. Rotate session evidence when privilege/identity changes; enforce session validity and ownership before reads/writes and again before delivering private or asynchronous results. Authenticate account actions through protected session evidence, not an email or learner key supplied by the client. Use established browser-session protections, including secure, HTTP-only session cookies, suitable same-site/CSRF controls, and no persistent "Remember me" or persistent login token.

Maintain login during the valid active browser session subject to configured idle and absolute expiry. Logout invalidates the session on the server, clears client credentials and account-specific drafts/views/context, prevents private-response caching, and suppresses pending replies for the ended session. Other open tabs must clear private views when notified of logout or on regaining focus before redisplay. Back navigation, old requests, and retries cannot regain private content without fresh login. After logout, return to unauthenticated account-entry screens; learning actions require fresh verified-account login. A logout may discard unacknowledged account edits; retain honest save status and explain this before discarding them.

Browser shutdown is not a dependable server notification; browser restoration can preserve session evidence. Do not promise that every browser close immediately revokes server access. Validate close/restore behavior in the supported browser profile and use explicit logout plus server-enforced expiry for the shared-device boundary. This limitation follows [OWASP's session-management guidance](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html); no numeric session lifetimes are selected here.

### SPEC23 — Email-based password recovery

**Input:** a forgot-password request for an email, followed by a recovery token and proposed new password.

**Output/state:** return a neutral request acknowledgement whether or not a verified account exists, without materially different account-existence signals. For an eligible verified account, request delivery of a password-reset link to its registered email. For an unverified account, retain the separate verification flow; a recovery request alone never verifies or authenticates an account. Delivery failure does not change the password or disclose private history.

Use an unpredictable, purpose/account-bound reset token, stored securely, with bounded validity and single-use consumption. Rate-limit requests and token attempts. Only successful token validation permits a password update under the selected policy; password replacement and token consumption must be atomic so concurrent replays cannot both succeed. Invalid, expired, reused, or wrong-purpose tokens return a limitation and a new-request action without changing credentials. On success, invalidate outstanding reset tokens and existing account sessions, notify the registered email, and require normal login with the new password. No automatic login follows recovery. The account's retained history remains intact.

These controls apply [OWASP's forgot-password guidance](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html). Token lifetimes, request limits, password rules, and email-service integration remain DEC09; mailbox access and external delivery are ASM11–ASM12 rather than software guarantees.



## Requirement-by-requirement argument

The statuses below are **argument status, not implementation/test results**:

- **Conditional:** the stated contracts give a proposed route to the requirement for the declared domain when their external premises hold. Domain/policy review, implementation conformance, and supporting evidence are still required.
- **Open:** a semantic, learner-level, or unbound-policy obligation prevents a complete justification. The named gaps must be resolved or the requirement's scope/claim revised.

The matrices below cover student BR and QR items. Staff requirements are traced in the [release scope](Scope.md). Assumptions are relevant external premises, not statements that the desired result already happens.

### Behavioral requirements

| REQ | SPEC | ASM | Argument status / remaining obligation |
| --- | --- | --- | --- |
| **BR01** | SPEC01, SPEC14, SPEC18 | ASM03, ASM05, ASM07 | Conditional: selectable reviewed exercises reach the student; review domain/content. |
| **BR02** | SPEC01, SPEC02, SPEC18 | ASM01, ASM07 | Conditional: entry and displayed history correspond to the student's work. |
| **BR03** | SPEC02–SPEC04, SPEC18 | ASM01, ASM07 | Conditional: meaning-preserving parsing and solution-set comparison establish the judgment; DEC01 must be bound. |
| **BR04** | SPEC03, SPEC04, SPEC18 | ASM01, ASM07 | Conditional: distinct software outcomes become distinct feedback about the intended transformation. |
| **BR05** | SPEC04, SPEC18 | ASM01, ASM05, ASM07 | Conditional for recognized reviewed patterns; teaching correctness depends on approved pattern/content and correct matching. |
| **BR06** | SPEC05, SPEC15, SPEC18 | ASM01, ASM07 | Conditional: version matching prevents old feedback being attributed to revised work. |
| **BR07** | SPEC06–SPEC09, SPEC17, SPEC18 | ASM02, ASM03, ASM07, ASM09 | Open: conversation transport is specified; meaningful Vietnamese tutoring still needs the content assurance in GAP02/GAP04. |
| **BR08** | SPEC06–SPEC09, SPEC12 | ASM01, ASM02, ASM04 | Open: correct context provision does not establish contextual relevance; GAP02. |
| **BR09** | SPEC08, SPEC09 | ASM02, ASM03 | Open: requested presentation can be recorded, but suitable generated explanation requires GAP02/GAP04. |
| **BR10** | SPEC08, SPEC09 | ASM02 | Open: the clarification transition is specified; detecting all consequential ambiguity remains GAP02. |
| **BR11** | SPEC08, SPEC10, SPEC11, SPEC14 | ASM02 | Open: permission controls are specified; information boundaries and semantic leakage remain GAP03. |
| **BR12** | SPEC12, SPEC15, SPEC16, SPEC18 | ASM04, ASM07, ASM08 | Conditional: delivered interaction events yield the authenticated account's history and assistance evidence without asserting understanding. |
| **BR13** | SPEC12, SPEC13, SPEC14 | ASM04, ASM06 | Conditional on the reviewed rule/metadata policy in DEC03; educational benefit is HYP03. |
| **BR14** | SPEC01, SPEC10, SPEC14, SPEC18 | ASM02, ASM07 | Conditional: explicit choices override recommendations and tutoring remains optional. |
| **BR15** | SPEC12, SPEC15, SPEC16, SPEC18, SPEC21, SPEC22 | ASM04, ASM07, ASM08, ASM11 | Conditional for verified, logged-in accounts within the declared storage/recovery model; DEC08/DEC09. |
| **BR16** | SPEC15, SPEC17, SPEC18 | ASM07, ASM08 | Conditional within the declared fault model; no assumption of uninterrupted API access. |
| **BR17** | SPEC06, SPEC09, SPEC18 | ASM01, ASM02, ASM07 | Conditional for expressing and carrying reasoning into the discussion; response quality remains a separate obligation. |
| **BR18** | SPEC02, SPEC04, SPEC18 | ASM03, ASM07 | Conditional for scope/input guidance; learner comprehensibility additionally needs GAP04. |
| **BR19** | SPEC04, SPEC08, SPEC09, SPEC11 | ASM01, ASM02, ASM05 | Open for arbitrary supported questions; reviewed rule cases can be justified, broader reasoning has GAP02. |
| **BR20** | SPEC08, SPEC10, SPEC11, SPEC17 | ASM01, ASM05, ASM09 | Open: checked sequences have a proposed justification, but complete content coverage and explanations have GAP02. |
| **BR21** | SPEC04, SPEC11, SPEC17, SPEC18 | ASM05, ASM07 | Open for unrestricted prose; rejecting identified invalid/uncheckable steps is specified, coverage has GAP02. |
| **BR22** | SPEC06, SPEC08, SPEC09 | ASM02 | Open: correction storage is specified; preventing all unsupported generated assertions remains GAP02. |
| **BR23** | SPEC02–SPEC05, SPEC12, SPEC18 | ASM01, ASM07 | Conditional: current valid path plus a valid terminal form establishes mathematical completion, not mastery. |
| **BR25** | SPEC16, SPEC18, SPEC21, SPEC22 | ASM04, ASM07, ASM11, ASM12 | Conditional on account controls and successful mailbox access/delivery; detailed policy parameters remain DEC09 and real-person identity has GAP05. |
| **BR28** | SPEC18, SPEC21, SPEC22, SPEC23 | ASM04, ASM07, ASM11, ASM12 | Conditional when the student can access the verified mailbox and the message arrives; safe failure is specified, not guaranteed delivery. DEC09 must be bound. |
| **BR29** | SPEC16, SPEC18, SPEC22 | ASM04, ASM07 | Conditional: server revocation and client clearing implement logout; browser closure alone is not a logout guarantee. Validate the supported session/restore profile under DEC08/DEC09. |
| **BR30** | SPEC01, SPEC16, SPEC18, SPEC21, SPEC22 | ASM04, ASM07, ASM11, ASM12 | Conditional: all learning entry points enforce verified-account login; registration/verification/recovery remain reachable without a prior session. Assess pre-practice barriers under OG1 and QR14. |

### Quality requirements

| REQ | SPEC | ASM | Argument status / remaining obligation |
| --- | --- | --- | --- |
| **QR01** | SPEC02–SPEC05, SPEC19 | ASM01, ASM05 | Conditional within the proposed exact domain; mathematical/code correctness obligations remain, and tests alone are insufficient. |
| **QR02** | SPEC03, SPEC10, SPEC11, SPEC19 | ASM01, ASM05 | Open: declared worked blocks can be checked, but all worked mathematics must be covered; GAP02. |
| **QR03** | SPEC06–SPEC09, SPEC19 | ASM01, ASM02 | Open: relevance postconditions and their thresholds need evidence and binding; GAP02/GAP04. |
| **QR04** | SPEC08, SPEC18, SPEC19 | ASM03, ASM07 | Open: Vietnamese text is a software output; actual comprehensibility requires learner evidence and thresholds; GAP04. |
| **QR05** | SPEC08, SPEC10, SPEC11, SPEC19 | ASM02 | Open: indirect answer disclosure and the permitted information policy require GAP03. |
| **QR06** | SPEC07, SPEC17, SPEC20 | ASM07, ASM09, ASM10 | Open until response targets and operating conditions are bound and demonstrated; GAP04. |
| **QR07** | SPEC05, SPEC12, SPEC15, SPEC17 | ASM04, ASM08 | Conditional: acknowledged committed state restores the account's work within DEC08's fault model; unsaved edits receive no durable-save acknowledgement. |
| **QR08** | SPEC18, SPEC19 | ASM07 | Conditional on the supported device/browser profile and successful keyboard/presentation verification. |
| **QR09** | SPEC06, SPEC15, SPEC16, SPEC21–SPEC23 | ASM04 | Open at the real-student boundary until the account mechanism and shared-device controls are validated; shared credentials/mailboxes retain GAP05. |
| **QR10** | SPEC04, SPEC08, SPEC11, SPEC19 | ASM05 | Open: a reviewed sample and checked equations do not ensure all generated prose is mathematically sound; GAP02. |
| **QR11** | SPEC06, SPEC08, SPEC09, SPEC19 | ASM02, ASM03 | Open: an altered presentation flag is not sufficient evidence of appropriate adaptation; GAP02/GAP04. |
| **QR12** | SPEC05–SPEC09, SPEC15, SPEC19 | ASM01, ASM02 | Open: revision binding is deterministic, but semantic coherence across messages needs GAP02/GAP04. |
| **QR13** | SPEC04, SPEC08, SPEC09, SPEC11, SPEC19 | ASM02 | Open: unsupported claims in free text remain possible despite structured evidence; GAP02/GAP04. |
| **QR14** | SPEC18, SPEC19, SPEC21–SPEC23 | ASM03, ASM07, ASM11, ASM12 | Open until learner tasks, audience, email conditions, and targets are specified and account-entry/practice usability is evaluated, including students blocked before login; GAP04. |
| **QR15** | SPEC10, SPEC12, SPEC15, SPEC19 | ASM04 | Conditional for MathCDT-delivered help; external assistance and actual reading remain unobserved. |
| **QR16** | SPEC12, SPEC13, SPEC19 | ASM04, ASM06 | Open until suitability/rule criteria are reviewed and evaluated; DEC03 and GAP04. |
| **QR17** | SPEC05, SPEC14, SPEC15, SPEC17, SPEC18 | ASM07, ASM08 | Conditional for tutoring-only faults while the other declared services remain available; DEC08. |
| **QR18** | SPEC16, SPEC19, SPEC21–SPEC23 | ASM04, ASM07, ASM11, ASM12 | Open until DEC09's security profile is bound and assessed; software identity and mailbox controls do not establish unique-person identity under GAP05. |

### Goals and organizational indicators

These arguments address BR/QR obligations, not a proof that every organizational/product/user goal is achieved. Broader understanding, error recovery, independent performance, and expanded effective access still require HYP01–HYP04 to be investigated. In particular, software can record `completed_without_tutoring` while the student has copied an answer or received external help. That record can satisfy QR15 without establishing UG3 or LI4. No dedicated analytics dashboard is implied.

## Worked conditional argument

Take a student's submitted transition from `2(x + 3) = 10` to `2x + 3 = 10`.

1. Under ASM01, those entries represent the transformation the student intends to check.
2. SPEC02 preserves their mathematical meanings. The original equation has solution set `{2}`; the submitted next equation has solution set `{7/2}`.
3. SPEC03 therefore returns `invalid`; it cannot return `valid` merely because the text resembles a familiar expansion.
4. SPEC04 binds that outcome to the exact transformation. SPEC05 prevents a later edit being judged using this superseded outcome, and SPEC18 presents the corresponding feedback.
5. Under ASM07, that feedback reaches the student through the supported input/display environment.

For this case, these premises give a conditional argument for BR03, BR04, and the relevant judgment under QR01. With ASM05 and a correctly matched reviewed expansion explanation, SPEC04 additionally supports BR05. They do **not** entail that the student now understands distribution or will solve the next equation independently. That further claim requires learner evidence rather than an assumption that the desired learning already occurred.

## Open obligations and counterexamples

| ID | Gap or counterexample | Resolution needed |
| --- | --- | --- |
| **GAP01** | Existing requirement drafts mixed stakeholder effects with prompt/checker/state procedures. ID matching alone would have hidden the distinction. | The BR/QR statements are rewritten at system level in this revision. Review their meaning and reconcile the older actor/use-case document before approving a baseline. |
| **GAP02** | Correct context and valid declared equation blocks can coexist with a wrong rule, irrelevant explanation, hidden worked step, or unsupported student claim in free text. | Establish a content/publication strategy adequate for the required claim, together with model evaluation. Restricted reviewed coverage can justify restricted cases; arbitrary generated prose has no universal guarantee here. Keep unestablished postconditions visible rather than assuming perfect model/validator behavior. |
| **GAP03** | A hint-mode response can reveal the full answer through ordinary language or an overly similar example. | Review and bind the information policy, evaluate disclosure scenarios, and establish enforcement adequate for the promised scope. A request-mode field or prompt instruction alone is insufficient. |
| **GAP04** | An explanation may satisfy a text rubric but still confuse the intended learner; missing latency/usability thresholds also prevent a definite acceptance decision. | Define the audience, rubrics, thresholds, operating profiles, and representative evaluations. Preserve the limits of finite evidence; revise overly broad claims where necessary. |
| **GAP05** | Two students sharing account credentials or a recovery mailbox cannot be distinguished by correct account-owner checks alone. | DEC04 selects the mechanism; validate authenticated-account isolation, recovery, logout, and switching. Retain ASM04/ASM11 limits rather than treating email verification as unique-person proof. |
| **GAP06** | Successful assistance or completion may reflect prior proficiency, copying, or temporary help rather than improved independent learning. | Evaluate HYP01–HYP04 using appropriate learner tasks and study conditions. Do not insert educational effectiveness into ASM as an accepted fact. |

## Decision register

| ID | Decision | Current status |
| --- | --- | --- |
| **DEC01** | Supported notation, `stack_v1` domain, terminal forms, and mathematical/error-pattern coverage | SPEC02–SPEC05 now describe the implemented `stack_v1` allowlist and STACK checking (see `docs/math-checker/stack-migration.md`). Review of the allowlist and of teacher-authored content against the intended audience remains pending; no error-pattern coverage exists yet. |
| **DEC02** | Permitted information for conceptual help, each hint level, worked current steps, full solutions, and analogous examples | Documented for the first slice as policy `tutoring-v1` in `docs/tutoring/assistance-policy.md`: four explicit levels, per-request permission, correction roots, and analogous-example rules. Runtime enforcement and expanded live evaluation remain pending; GAP03 is not closed. |
| **DEC03** | Recommendation rules, reviewed metadata, tie order, and no-history fallback | SPEC13 is a proposed simple policy, not an agreed model of student ability. |
| **DEC04** | Identity mechanism and shared-device/session behavior | Release scope: email/password registration, email verification, and login required before all learning activities; each attempt belongs to its authenticated account from creation. Keep retained history, email password recovery, active-browser-session login without "Remember me", and visible logout. Guest access, temporary guest history, and guest-to-account saving are outside release scope. SPEC16/SPEC21–SPEC23 define the active contracts. Detailed security/delivery parameters are DEC09; identity validation remains GAP05. |
| **DEC05** | Audience, quality rubrics/thresholds, performance bounds, and evaluation tasks | Pending as recorded in Quality_Requirements.md; no numeric values are invented. |
| **DEC06** | API provider/model, generation settings, context capacity, and supported response contract | Selected: Google Gemini API, `gemini-2.5-flash`, text-only. The v1 operation contract defines a 24,000-character bounded context, 2,048 output tokens, temperature 0.7, a 60-second provider timeout, and structured candidates. These are implementation defaults, not measured acceptance targets; actual quota/access, usage, and model behavior require verification. Training/fine-tuning and local inference remain excluded. |
| **DEC07** | Complete mathematical/disclosure coverage for generated content and reviewed fallback coverage | Unresolved; critical to GAP02/GAP03 and the strength of any correctness claim. |
| **DEC08** | Supported client/workload environment and persistence/failure-recovery model | Unresolved; required for operational claims and tests. |
| **DEC09** | Account-security and email-delivery parameters | Selected v1 profile (2026-10-25), recorded in [DEC09 — v1 account-security profile](#dec09--v1-account-security-profile), including accepted deviations from SPEC21–SPEC23. These are parameters of the agreed DEC04 scope, not a reopening of that scope. |
| **DEC10–DEC13** | Admin and Teacher roles: record visibility, consent for minors, account deletion, staff session parameters | Defined in the [release scope](Scope.md) with SPEC25–SPEC29. DEC11 remains an open release gate. |

### DEC09 — v1 account-security profile

**Principle:** no auth-specific tables. Account state lives in `accounts`; sessions, CSRF tokens, and email links are stateless HMAC-SHA256 signatures under one server secret (`SECRET_KEY`, environment only, never committed). Only the standard library is used (`hashlib.scrypt`, `hmac`, `secrets`).

**Stored state** (`accounts`, migration 002): `email` (unique, stored normalized), `password_hash` (scrypt), `verified_at` (null = unverified), `session_epoch` (integer, incremented by logout and password reset).

| Parameter | v1 value |
| --- | --- |
| Email service | One `send_email(to, subject, body)` function; development writes the message and link to the server log. A real provider replaces the function body when chosen. |
| Email comparison | Trim surrounding whitespace and lowercase before storage and lookup; uniqueness is enforced by a database constraint on the normalized value. |
| Password policy | 8–128 characters, no composition rules (NIST SP 800-63B). Stored with scrypt; unknown-email logins still run one scrypt so timing does not reveal registration. |
| Session evidence | Secure, HTTP-only, same-site cookie `account_id.epoch.issued_at.HMAC(...)` with no `Max-Age` (browser-session cookie, no "Remember me"). Valid only while the signature matches, `now − issued_at < 12 h`, and its epoch equals `accounts.session_epoch`. |
| Session lifetimes | Absolute 12 h. No idle expiry. |
| CSRF | `X-CSRF-Token = HMAC("csrf", session cookie)`, required on unsafe methods. |
| Verification link | `account_id.HMAC("verify", account_id, email)`. No expiry; reuse is harmless (idempotent `verified_at`). Verifying never logs the student in. |
| Reset link | `account_id.issued_at.HMAC("reset", account_id, issued_at, password_hash)`. Valid 30 min. Embedding the current hash makes it single-use and voids every other outstanding reset link once the password changes. The update is a compare-and-set on the old hash, so concurrent replays cannot both succeed. Success increments `session_epoch` and sends a notification email. |
| Logout | Increments `session_epoch` and clears the cookie. This ends the account's sessions on **all** devices. |
| Request limits | None in the application. Login and registration are throttled per IP by the reverse proxy (`limit_req`) at deployment; scrypt cost slows online guessing. |
| Browser close/restore | Not treated as logout (SPEC22). Shared-device protection relies on explicit logout and the 12 h absolute expiry. |

**Accepted deviations from SPEC21–SPEC23 for v1:**

1. **Verification link has no expiry and is not consumed** (SPEC21 requires "unexpired and unconsumed"). Accepted because verification grants no access without the password.
2. **No idle session expiry** (SPEC22 requires idle and absolute expiry). An unattended, unclosed shared browser stays logged in for up to 12 h. Revisit when shared-device validation (FM12) is run.
3. **No application-level request limits** for registration, verification, resend, recovery, or token attempts (SPEC21, SPEC23). Proxy IP throttling covers login/registration at deployment. Add resend/recovery limits before a real email provider is connected, because email can then be used to flood an inbox.
4. **Logout is account-wide**, a stronger behavior than SPEC22's per-session invalidation.

**Known ceiling:** exposure of `SECRET_KEY` allows forging any session or link; rotating the key logs out every student and voids all outstanding links.

## Reserved guest contracts and traceability

| Reserved ID(s) | Status |
| --- | --- |
| **SPEC24** | Guest lifetime and transfer to a verified account are outside release scope. |
| BR24, BR26, BR27; QR19 | Guest behavior and transfer quality remain reserved in the requirements documents. |

The documents provide a candidate requirements argument and explicit implementation obligations. No implementation, assumption validation, learner study, numerical quality approval, or completed entailment proof is claimed by this specification.
