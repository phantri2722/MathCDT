# MathCDT Software Specifications and Requirements Argument

The STACK contracts below describe the current checker. Release requirements and known implementation gaps are identified separately. See the [scope and implementation status](Scope.md) and [STACK migration notes](../math-checker/stack-migration.md).

## Representations and proposed defaults

Names in backticks are logical fields or events, not a database schema or a selected API format. A conforming implementation may represent them differently while preserving the contracts.

- An `attempt` associates a trusted account owner, reviewed `exercise_key`, original equation, ordered steps/revisions, checking feedback, tutoring exchanges, and assistance evidence. `learner_key` denotes that account owner; an email address is not the owner key. Every attempt belongs to the authenticated account from creation.
- An account has an email address, a password verifier, and an email-verification state. An authenticated session refers to that account. Neither session evidence nor account credentials may be supplied to the LLM.
- A `step` retains entered text, parsed equation when available, and a revision identity. A checking result refers to a submitted path prefix and is stored against its predecessor and current revision pair. The saved result includes `is_terminal`.
- Checking outcomes are `valid`, `invalid`, `unsupported`, or `check_failed`; pending and superseded results are separately identified as not current judgments.
- A tutoring request binds the selected step/revision, question, optional reasoning, requested presentation, and assistance permission. Relevant prior evidence is optional and its absence is explicit.
- The first tutor uses Google's hosted Gemini API with `gemini-2.5-flash`, replacing the earlier open-source-model shortlist. Generation is text-only; training, fine-tuning, local inference, and multi-model routing are outside this slice. Current experiments use a free-tier project subject to its access/quota; the model ID alone does not establish free billing.
- The versioned [tutoring assistance policy](../tutoring/assistance-policy.md) defines `concept`, `hint`, `worked_step`, and `full_solution`. A request for an analogous example is separate from permission to reveal the current exercise's solution. These are documented contracts, not claims of implemented or perfect disclosure enforcement.

## Software contracts

**Common learning-access precondition:** exercise selection, attempt creation/read/write, checking, tutoring, recommendations, and history/save/resume requests require a valid authenticated session for an account with verified email under SPEC16/SPEC22. Enforce this at the API, including direct requests; hiding controls is insufficient. Registration, verification/resend, login, and password recovery remain accessible without prior login under SPEC21/SPEC23. Internal mathematics/tutoring modules receive only authorized practice requests. Guest access is outside release scope. Staff practice-record access follows SPEC27 in the [release scope](Scope.md).

### SPEC01 — Exercise selection and attempts

**Input:** request to list or select a reviewed `exercise_key` under the current `learner_key`.

**Output/state:** return selectable reviewed exercises with their statements; selection creates or opens an attempt containing that exercise's original equation. Selection offers reviewed, non-retired exercises visible to the caller (`public` exercises or `assigned` exercises with an active assignment for that student). Each exercise reports its `problem_kind`, `assume_pos`, `visibility`, and optional display-only `statement`, which selection copies into the attempt. The current authoring endpoint enforces the STACK syntax allowlist for the exercise's `problem_kind` and rejects already-solved forms (`SPEC26`). The separate preview can report mathematical warnings for identities or no-real-solution cases. Reject missing, unreviewed, or unauthorized private keys with an explanatory result. Selection does not depend on accepting a recommendation or using tutoring. Content review status is enforced by software; source mathematics and metadata have the external dependencies in ASM05 and ASM06.

Exercise listing/selection requires verified-account login. Selection creates or opens only an account-owned attempt; a missing, expired, or unverified session returns an access limitation with the applicable login/verification action under SPEC16/SPEC22.

### SPEC02 — Input interpretation and supported domain

**Input:** the stored exercise and student step text in Maxima-compatible notation. The browser uses MathLive for entry, converts to Maxima notation for submission, and uses KaTeX for display.

**Implemented exercise families:** every exercise has a `problem_kind` (`exercises.problem_kind`, default `equation`), copied to the attempt when it is created. The nine kinds use two grading modes. Checking uses the real-number context. The kinds describe the reviewed content and intended use of the adapter. Passing the authoring allowlist alone does not establish that CAS solving or completion is supported for every expression it admits.

| `problem_kind` | Mode | Domain | Notation beyond numbers, variables, and `+ - * / ^ ( )` |
| --- | --- | --- | --- |
| `equation` | step chain | Linear and quadratic equations (including irrational real roots), variable denominators, absolute value, linear and quadratic inequalities, systems joined by `and`/`or`, exponential and logarithmic equations. The optional `assume_pos` flag treats the variables as positive. | `=`, `<`, `>`, `<=`, `>=`, `sqrt`, `abs`, `pi`, `e`, `ln`, `lg`, `logbase(x, b)`, `and`, `or`. `log` is rejected to avoid confusing base 10 with the natural logarithm. |
| `evaluate` | step chain | Numeric values: fractions, powers, geometric formulas, sequence terms, GCD/LCM, combinations, factorials, simplified radicals. | `sqrt` of integers only, `abs`, `pi`, `gcd`, `lcm`, `binomial(n, k)` or `C(n, k)`, `n!` for an integer `n` from 0 to 20. |
| `expand` | step chain | Expanding and simplifying a polynomial. | `abs`, `pi` |
| `factor` | step chain | Factoring a polynomial in one variable. | `abs`, `pi` |
| `prime_factor` | step chain | Prime factorization of an integer of at least 2. Steps use integers, `*`, `^`, and parentheses only. | none |
| `derivative` | final answer | Derivative of an expression in one variable. | `sin`, `cos`, `tan`, `exp`, `ln`, `sqrt`, `abs`, `pi`, `e` |
| `integral` | final answer | Antiderivative of an expression in one variable. The answer must include the constant `c` (`c` or `C` is accepted). | same as `derivative` |
| `vector` | final answer | Vector addition, subtraction, and dot product (`.`) on lists of 1 to 6 components. | `[...]`, `.`, `sqrt`, `abs`, `pi` |
| `set` | final answer | `union`, `intersection`, and `setdifference` on finite sets of at most 20 elements. | `{...}`, `union`, `intersection`, `setdifference` |

`assume_pos` is valid only for `equation` and is rejected for every other kind (database constraint and service validation). In step-chain mode the student writes successive equivalent steps. In final-answer mode (`derivative`, `integral`, `vector`, `set`) STACK compares only the submitted line with the computed answer. Earlier steps are validated for syntax but do not contribute to the verdict, and a line that is not the final answer is `invalid`.

**Authoring:** the allowlist accepts only the variables, functions, relations, and arithmetic syntax declared for the exercise's `problem_kind`. Write multiplication explicitly, for example `2*(x+3)=10`. A variable is a single letter other than `e` and `i`, or a letter with a short subscript such as `u_n`. Exponents are whole numbers from 0 to 10 (20 for `prime_factor` learner input). A constant base (a number or `e`) can take a variable or parenthesized exponent in `equation`, as in `2^x` or `e^(x+1)`. Authoring and student inputs have separate validation rules and bounds. The student path is limited to 50 steps and a bounded request size, and a student step may use only variables that appear in the exercise. The server converts finite decimals such as `0.4` to exact fractions and inserts `*` between a number and a following letter, so MathLive output like `3d=9` reaches STACK as `3*d=9`. Preserve the submitted step text with its revision.

**Exercise statement:** an exercise may carry an optional `statement` (`exercises.statement`, copied to `practice_attempts.statement`) with the problem in words. See the limitations below.

**Known limitations:**

1. The `statement` text is display-only. STACK does not parse or grade it, so a step that translates the words into an expression is not checked against the text. Every check starts from `equation_text` (the attempt's `original_equation`).
2. Trigonometric equations are not part of `equation` and are not sent through `EquivFirst`. STACK grades their general solution incorrectly (`sin(x)=1/2` followed by `x=pi/6` is accepted, but the solution family with `+ 2*k*pi` is rejected). `sin`, `cos`, and `tan` appear only in `derivative` and `integral` expressions.

**Outcomes:** input outside checking limits or rejected by STACK input validation is `unsupported`. A technical checker failure is `check_failed`. The active adapter and supported examples are in the [STACK migration notes](../math-checker/stack-migration.md).

### SPEC03 — Mathematical checking

**Input:** the original exercise, the ordered current steps that precede the proposed step, and the proposed step.

**Current check:** send the chain to STACK/Goemaxima. For the step-chain kinds (`equation`, `evaluate`, `expand`, `factor`, `prime_factor`), STACK uses `EquivFirst` with `assume_real` (`assume_pos` when the exercise sets that flag) to check the chain relative to the original exercise. For the final-answer kinds (`derivative`, `integral`, `vector`, `set`), STACK uses `input: algebraic` and compares only the submitted line with the computed answer using `Diff`, `Int`, `EqualComAss`, or `Sets`; an earlier step does not affect the verdict. Return `valid` or `invalid` when a supported mathematical verdict is available, `unsupported` on rejected student input, and `check_failed` on a technical failure. A chain failure does not necessarily isolate the last step as the first mathematical error.

Preserve support for alternative valid paths. Verify behavior with reviewed cases for each declared family, including domain restrictions and transformations that add or remove solutions. A successful verdict establishes the result of the configured chain check. It does not on its own explain the student's method or establish learner understanding.

### SPEC04 — Checking feedback and recognized errors

**Input:** the chain check result and the revision pair to which the attempt saves it.

**Current output:** show distinct Vietnamese feedback for valid, invalid, unsupported, and technical-failure outcomes. The checker currently returns generic wording for these statuses. The contextual tutor may explain a selected step using the saved result and current work.

**Reviewed error evidence under BR05:** the practice service records a versioned match for an exact invalid check when a single active reviewed signature and skill tag apply. Signatures are scoped to the problem kind, assumptions, skill, and checked work. The development catalog exercises diagnoses in all supported STACK kinds. Enabled adaptive tutoring can use the explanation for the selected first blocking check.

### SPEC05 — Revision, result freshness, and completion

**Input:** a submitted step or revision, a retry of a technical check failure, or a change to the active path.

**State/output:** retain revisions and checks. A step submission checks its current prefix. An edit also rechecks affected later prefixes in order. The active path derives results from current step and predecessor references. Retry is available for a current `check_failed` step and records a fresh checking result. A technical failure preserves the submitted work.

**Completion:** require a contiguous current path with a `valid` check for every step and true `is_terminal` on the final check. `is_terminal` depends on the `problem_kind`:

- `equation`: STACK's solved-form predicate accepts equality or inequality clauses, including conjunctions or disjunctions of clauses, that compare a variable from the problem with a finite real constant. Equality requires the variable on the left.
- `evaluate`: the last line equals the computed value (`EqualComAss`). When the problem contains `sqrt`, the radical must also be simplified: square-free radicands, no radical in a denominator, a reduced fraction, and combined like radicals. A last line that still contains `gcd(...)`, `lcm(...)`, `binomial(...)`, `C(...)`, or `!` is never terminal.
- `expand`: the last line is the expanded form (`Expanded`). `factor`: the last line is the factored form (`FacForm`).
- `prime_factor`: every factor of the last line is a prime or a prime power `p^k` with `k >= 2`. Both `2*2*2*3*3*5` and `2^3*3^2*5` are accepted. `5^1`, `6*60`, and the original number are not.
- `derivative`, `integral`, `vector`, `set`: the submitted line matches the computed answer, so a valid step is terminal.

The terminal predicate and the equivalence verdict both matter. A final answer-shaped entry does not repair an invalid earlier path. Teacher preview can identify identities and no-real-solution cases. Its preview status does not guarantee those cases have a recognized student terminal form.

### SPEC06 — Tutoring context

**Input:** a tutoring request bound to an owned attempt and current saved step/revision, or an explicit selection of its original equation.

**Output:** assemble context containing the question, optional student reasoning, original equation, selected work, relevant preceding work, current checking outcomes, assistance permission, requested presentation, relevant exchanges, and available learner-specific practice evidence. Only the current learner's records are eligible. Explicitly distinguish missing evidence from evidence of success or difficulty.

Use only history authorized for the current account. Never include email addresses, passwords, session credentials, verification links, or recovery tokens in tutoring context.

Current work and explicit student corrections take precedence over older interpretations. If the API context limit requires omission, preserve the current request, selected work, checking state, and permission first; identify omitted history rather than inventing a summary or pretending the context is complete. This contract supplies information; it does not establish that the resulting text meets SPEC08.

The [tutoring operation contract](../tutoring/implementation-contract.md) binds the original equation, selected revision, and predecessor, outcome, and feedback to the exact current check. The browser supplies the selection, question, optional reasoning, help level, presentation, parent exchange, expected practice version, and request key. Published parent exchanges belong to the same attempt. When tutoring adaptation is enabled, the server can include a reviewed diagnosis and one applicable prior strategy from the owner's visible work. The bounded model context uses reviewed text and records internal evidence references in the server-side manifest.

### SPEC07 — API requests and response binding

**Input:** context from SPEC06 and the selected provider/model configuration.

**Output/state:** issue an API request bound to the attempt, question, selected revision, and request identity. Treat the response as a candidate, not an authoritative checking result or authorization to reveal more help. Retain the configuration/version identity where available for evaluation.

Malformed, failed, or timed-out responses go to SPEC17. A response to superseded work must not be inserted as advice about the current revision: suppress it or attach it only to explicitly identified historical work. Successful candidates pass through the response, permission, and mathematical publication contracts before being shown. No model response can alter stored checking outcomes or select another student's records.

The tutoring request is reserved in a short transaction, generated without an open database transaction, and conditionally finalized after session and practice-version checks. No automatic provider retry or model fallback occurs. Same-key replay returns committed state without a second generation; an expired pending request cannot publish a late result. Exact states, time bounds, HTTP behavior, and explicit retry semantics are defined in the operation contract.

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

Adaptive tutoring may offer a concept explanation or hint for the current attempt version. The learner can dismiss the suggestion or explicitly select it before sending a question. Selecting the level alone creates no tutoring exchange.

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

The [tutoring database design](../tutoring/database-design.md) adds one `tutoring_exchanges` table to the existing five practice tables. Each row binds a question and its request status to an attempt, selected revision/check, optional published parent, requested permission, and any committed published response. Published clarification-only messages and service notices do not count as tutoring assistance; actual explanations, hints, examples, worked steps, and solutions do. Failed, pending, rejected, or stale candidates are not published help. Revision edits retain earlier published assistance; a derived assistance flag does not alter the practice checker's completion judgment.

The adaptation service derives mastery, error, strategy, performance, and support from one snapshot of the learner's visible attempts. New practice checks store the attempt version of the saving mutation, which can establish ordering relative to tutoring publication. Legacy episodes with unknown order contribute offers only.

### SPEC13 — Recommendations

**Input:** eligible reviewed exercises, reviewed skill/difficulty metadata, and existing practice evidence.

**Rule-based output:** baseline mode uses the fixed order. Targeted mode first checks for a recognized error on the latest eligible attempt, then considers comparable same-skill practice after a completed attempt with published tutoring. Profile mode also considers skills with at least three mastery observations and uses recent completion rates to break mastery ties. Two opt-in extensions preserve the baseline default and existing `targeted`/`profile` behavior: `profile_continue` adds `support_dependent_skill` (skills with zero independent mastery and at least three published teaching exchanges, ranked by offered count descending) and `continue_recent_skill` when earlier rules return no candidate; `embedding` additionally adds `embedding_similar_practice` for same-`problem_kind` transfer using stored embeddings of reviewed `public` exercises only (`migration 012`, offline backfill), sending no student data to external providers on recommendation reads, preserving `Cache-Control: no-store`, and falling back to baseline when vectors are missing, stale, or no longer `public`. Every mode preserves reviewed bank eligibility and unattempted candidates. The [adaptation design](Adaptation.md) defines the stable ordering, unknown evidence, and reason codes. DEC03 review governs learner rollout. Observed publication establishes that help was offered.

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

**Output:** an assessment record for each relevant QR with the sample, configuration, reviewed expectations, observations, pass/fail counts, failures, repeated-run variability, and unresolved conditions. Missing required profile values produce `not_assessable`, not `passed`. Include family-specific STACK fixtures and injected checker failures as described in QR01 and QR07. A reviewed acceptance sample for QR10 permits no materially incorrect mathematical reasoning; this is a sample gate, not a universal production guarantee.

Test the software contracts directly, including wrong/missing/late model responses, stale revisions, saved-state recovery, account changes, unauthenticated/unverified learning requests, verification/password recovery, and logout/expiry. Include email failure/delay and link replay scenarios. Independently review generated language and observe representative learner tasks. Record reviewer disagreement and its resolution. Sample evaluation does not prove all future output postconditions or causally establish learning; preserve HYP01–HYP04 as empirical questions.

### SPEC20 — Response-time measurement

**Input:** checking/tutoring request events and corresponding complete usable response events under the declared workload and environment.

**Output:** measure elapsed time using a consistent client-side monotonic clock from submission to complete usable response. Report checking and tutoring separately, with failures/timeouts explicitly counted as not meeting the usable-response objective. Report the 90th-percentile usable-response latency together with the total request count, completed-response count, failure fraction, and fraction meeting the agreed time bound; do not hide failures by reporting only successful latency.

If the time bounds, acceptable failure fraction, workload, output-size policy, or environment are absent, QR06 remains unassessable. The application must enforce configured deadlines and failure behavior, but cannot make an external provider satisfy an unestablished latency bound. ASM09, ASM10, ASM15, and DEC05/DEC08 constrain any resulting claim.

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

## Staff AI authoring and batch assignment contracts

The routes below are mounted under `/api/v1` (`server/src/modules/practice/api.py`, `batch_api.py`). All batch routes require a `mathcdt_session` cookie and `X-CSRF-Token` header (`401` on missing/invalid session, `403` on CSRF failure or non-staff caller), reject unknown fields (`extra="forbid"`, `422`), return `503` when storage or STACK is unavailable, and keep drafts and chat history in client memory until `/assignments/batch` commits. Single-item `ai-classify` and `ai-generate`, plus `ai-generate-batch` and `ai-refine-batch`, route through the configured authoring provider (Gemini by default, or `OpenAICompatAuthoringProvider` when `AUTHORING_PROVIDER=openai_compat`).

### `POST /api/v1/exercises/ai-classify`

**Input (`AIClassifyExerciseRequest`):** `equation_text` (1–1024 chars) and optional `statement` (up to 2000 chars), submitted by a verified `teacher` or `admin`.

**Output (`AIClassifyExerciseResponse`):** calls the active authoring provider (`classify_exercise`), sanitizes `assume_pos` (`equation` only), restricts `primary_skill_key` to active reviewed skills, clamps `difficulty_rank` to `1..5`, runs STACK preview (`_evaluate_candidate`), and returns `problem_kind`, `assume_pos`, `primary_skill_key`, `difficulty_rank`, and `preview` without persisting.

### `POST /api/v1/exercises/ai-plan-batch`

**Input (`PlanBatchRequest`):** `student_ids` (1–100 `PositiveId`s), `count_per_student` (`1..3`, default `1`), `intent` (up to 2000 chars), and optional `skill_key`, `problem_kind`, and `target_difficulty` (`1..5`).

**Output (`PlanBatchResponse`):** reads a consistent learner snapshot (`LearnerDigestService.read_snapshot`) with no LLM call. Excludes `unverified` (`"Chưa xác thực email"`) and `invalid_target` IDs into `excluded`, classifies verified students into `cold_start`, `lapsed`, `support_dependent`, `weak`, `advanced`, or `developing`, rejects totals above 100 planned rows across verified students (`422`), and returns deterministic `specs` (`student_id`, `segment`, `skill_key`, `problem_kind`, `target_difficulty`, `count`, `confidence`, `rationale`, `evidence`, and expanded `rows` with `spec` including `row_id = "{student_id}:{slot}"`, `has_difficulty_anchor`, `confidence`, `rationale`, `evidence`).

### `POST /api/v1/exercises/ai-generate-batch`

**Input (`GenerateBatchRequest`):** `rows` (1–15 `GenerateRow` items covering at most 5 distinct `student_id`s, each carrying `BatchRowSpec` + `hint`), `draft_rows` (0–100 `ExistingDraftRow` items with optional `equation_text` for ready rows; no duplicate `row_id` within either list and union `<= 100`), and `intent` (up to 2000 chars).

**Output (`GenerateBatchResponse`):** loads the snapshot and closes DB transactions before calling the provider. Ready rows in `draft_rows` are not regenerated and do not count against the 5-student per-request limit, while their `equation_text` participates in `duplicate_draft` checking. Outbound prompts replace student/row IDs with sequential aliases (`HS-001`, ...) and redact emails, names, IDs, transcripts, and steps from `intent` and `hint` via `redact_chat`. Candidates run under bounded concurrency and request/attempt budgets (Gemini defaults: 4 slots, 135s request budget, 45s + 2×STACK attempt budget; OpenAI-compat uses `OPENAI_COMPAT_MAX_CONCURRENT_CALLS`, `OPENAI_COMPAT_REQUEST_BUDGET_SECONDS`, and `OPENAI_COMPAT_TIMEOUT_SECONDS`), undergo schema, `problem_kind`/`assume_pos`, STACK (`ok`, or `no_real_solution` when `allow_no_solution` is set), skill-structure, difficulty (`1..5`), and duplicate checks (`duplicate_public`, `duplicate_history`, `duplicate_draft`, `duplicate_batch`), with at most one retry for repairable validation failures. Returns `rows` discriminated by `status` (`"ready"` with `BatchExercise`, or `"error"` with `code`, `reason`, `retryable`).

### `POST /api/v1/exercises/ai-refine-batch`

**Input (`RefineBatchRequest`):** `draft` (1–100 `RefineDraftRow` items with unique `row_id`s and consistent `segment` per student), `draft_revision` (`^[A-Za-z0-9_-]{1,64}$`), `instruction` (1–2000 chars), `scope` (`all`, `student_ids`, or `row_ids`), and `history` (0–6 `RefineChatTurn`s). `RefineRoute` enforces a 64 KiB (`65_536` bytes) request body limit (`413`).

**Output (`RefineBatchResponse`):** re-checks target eligibility in snapshot (`422` if any scoped student is unverified/invalid), maps student/row IDs to HMAC-SHA256 session-bound aliases (`HS-<hex16>`), redacts identifiers and raw math, trims oldest `history` turns to keep outbound provider JSON within 64 KiB (`MAX_PROVIDER_PAYLOAD_BYTES`), acquires one `authoring_slots` permit (returning `429` immediately if busy), and validates strict provider output (`keep`, `remove`, `regenerate`, `add` — via `WireBatchInterpretation` on OpenAI-compat or `BatchInterpretation` on Gemini). Enforces scope boundaries, max 3 rows per student, and max 100 rows per draft, returning `draft_revision`, `operations` (`keep`/`remove` with `row_id`, or `regenerate`/`add` with `GenerateRow` `spec`, `has_difficulty_anchor`, `confidence`, `rationale`, `evidence`), and redacted `history_turn`. Provider failures map to `429` (`quota`), `502` (`malformed`/`empty`/`truncated`/`provider_error`/`configuration`/`access`/`blocked`), or `504` (`timeout`).

### `POST /api/v1/assignments/batch`

**Input (`PublishBatchRequest`):** `batch_key` (client UUID retained across retries), `rows` (1–100 `PublishRow` items with unique `row_id`s, `equation_text`, `problem_kind`, `assume_pos`, `allow_no_solution`, optional `statement`, `primary_skill_key`, `difficulty_rank` 1–5), `due_at` (timezone-aware ISO 8601 datetime), and optional `note` (up to 1000 chars).

**Output/state (`list[AssignmentResponse]`, `201 Created`):** re-checks staff role, verified student targets, active primary skills, intra-batch and history/attempt duplicates, and parallel STACK publishability (`_validate_publishable` with `require_stack=True`, returning `503` on `StackTechnicalError`), then atomically writes `assigned` exercises (`exercise_key = "ai-{batch_key}-{row_id}"`), primary skill tags, and `exercise_assignments` in one transaction. Replaying the exact same `batch_key` and payload returns the existing assignments with `201`; reusing `batch_key` with different rows, metadata, or author returns `409 Conflict`.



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
| **BR03** | SPEC02–SPEC04, SPEC18 | ASM01, ASM07, ASM15 | Conditional on the declared STACK domain and validated equivalence behavior under ASM15 and DEC01. |
| **BR04** | SPEC03, SPEC04, SPEC18 | ASM01, ASM07, ASM15 | Conditional: distinct software outcomes become distinct feedback about the intended transformation. |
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
| **QR01** | SPEC02–SPEC05, SPEC19 | ASM01, ASM05, ASM15 | Conditional within the reviewed STACK domain. Validate family-specific equivalence, terminal forms, and result mapping under ASM15. |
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

Take a student's submitted transition from `2*(x + 3) = 10` to `2*x + 3 = 10`.

1. Under ASM01, those entries represent the transformation the student intends to check.
2. SPEC02 preserves their mathematical meanings. The original equation has solution set `{2}`; the submitted next equation has solution set `{7/2}`.
3. The expected STACK verdict under SPEC03 is `invalid`. Check that expectation against the configured service; a fixture's mathematical argument does not verify the adapter by itself.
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
| **DEC01** | STACK notation, supported exercise families, solved forms, and error-pattern coverage | SPEC02 through SPEC05 describe the current checker: nine `problem_kind` values in step-chain and final-answer modes. Confirm release coverage with reviewed cases and live STACK verification. Trigonometric equations stay excluded and the `statement` text is not graded (SPEC02 limitations). Reviewed error patterns cover one two-step linear family only. |
| **DEC02** | Permitted information for conceptual help, each hint level, worked current steps, full solutions, and analogous examples | Documented as policy `tutoring-v1` in `docs/tutoring/assistance-policy.md`: four explicit levels, per-request permission, correction roots, and analogous-example rules. Runtime enforcement and expanded live evaluation remain pending; GAP03 is not closed. |
| **DEC03** | Recommendation rules, reviewed metadata, tie order, and no-history fallback | SPEC13 is a proposed simple policy, not an agreed model of student ability. Opt-in `profile_continue` and `embedding` modes are implemented with Phase B0 offline evaluation (`evaluation/adaptation/b0_step1_report.md`); formal human DEC03 sign-off for rollout remains pending. |
| **DEC04** | Identity mechanism and shared-device/session behavior | Release scope: email/password registration, email verification, and login required before all learning activities; each attempt belongs to its authenticated account from creation. Keep retained history, email password recovery, active-browser-session login without "Remember me", and visible logout. Guest access, temporary guest history, and guest-to-account saving are outside release scope. SPEC16/SPEC21–SPEC23 define the active contracts. Detailed security/delivery parameters are DEC09; identity validation remains GAP05. |
| **DEC05** | Audience, quality rubrics/thresholds, performance bounds, and evaluation tasks | Pending as recorded in Quality_Requirements.md; no numeric values are invented. |
| **DEC06** | API provider/model, generation settings, context capacity, and supported response contract | Selected: Google Gemini API, `gemini-2.5-flash`, text-only. The tutoring operation contract defines a 24,000-character bounded context, 2,048 output tokens, temperature 0.7, a 60-second provider timeout, and structured candidates. These are implementation defaults, not measured acceptance targets; actual quota/access, usage, and model behavior require verification. Training/fine-tuning and local inference remain excluded. |
| **DEC07** | Complete mathematical/disclosure coverage for generated content and reviewed fallback coverage | Unresolved; critical to GAP02/GAP03 and the strength of any correctness claim. |
| **DEC08** | Supported client/workload environment and persistence/failure-recovery model | Unresolved; required for operational claims and tests. |
| **DEC09** | Account-security and email-delivery parameters | The [development account profile](#dec09--account-security-and-email-delivery) records the current defaults. Verify release email delivery and operating limits under SPEC21 through SPEC23 and QR18. |
| **DEC10–DEC13** | Admin and Teacher roles: record visibility, consent for minors, account deletion, staff session parameters | Defined in the [release scope](Scope.md) with SPEC25–SPEC29. DEC11 remains an open release gate. |

<a id="dec09--v1-account-security-profile"></a>

### DEC09 — Account security and email delivery

The settings below describe development behavior. For release, configure real email delivery and evaluate expiry, resend and recovery limits, replay, session revocation, and access failures under QR18.

**Principle:** no auth-specific tables. Account state lives in `accounts`; sessions, CSRF tokens, and email links are stateless HMAC-SHA256 signatures under one server secret (`SECRET_KEY`, environment only, never committed). Only the standard library is used (`hashlib.scrypt`, `hmac`, `secrets`).

**Stored state** (`accounts`, migration 002): `email` (unique, stored normalized), `password_hash` (scrypt), `verified_at` (null = unverified), `session_epoch` (integer, incremented by logout and password reset).

| Parameter | Development value |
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

**Development differences from SPEC21 through SPEC23:**

1. **Verification link has no expiry and is not consumed** (SPEC21 requires "unexpired and unconsumed"). Verification still requires the password at sign-in.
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
