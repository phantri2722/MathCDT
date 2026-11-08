# MathCDT System Features

## Product and audience

MathCDT is an adaptive mathematics practice system that helps students understand solution steps, recover from difficulties, and practise with increasing independence. Students are the only application users in v1, and the interface and tutoring use Vietnamese.

The initial content is a small, reviewed bank of one-variable linear equations. Students must register, verify their email, and log in before accessing any exercise, practice, checking, tutoring, recommendation, or personal history. An existing open-source LLM accessed through an API supports tutoring; mathematical checking has its own contracts and cannot be overridden by the LLM.


## Main student workflow

1. Register with email and password, verify the email, and log in. Returning students start at login.
2. Select a reviewed exercise or resume saved unfinished work.
3. Enter successive solution steps, request checking, and revise work as needed.
4. Optionally discuss a selected step with the tutor and choose the amount of help.
5. Continue until the current checked solution path establishes completion.
6. Review saved work, choose another exercise or an explained recommendation, and log out.

## V1 feature catalog

Every feature below belongs to the intended v1 scope. Inclusion does not imply that its detailed policy is finalized or that its quality obligations have been demonstrated.

### F01 — Registration, email verification, and login

**Student value:** Access personal practice and tutoring through an account that retains work across visits and devices.

- Register with an email address and password, verify the address through an emailed link, and log in with valid credentials.
- Provide verification/resend and account-entry actions before login; explain pending, failed, invalid, or expired actions and the available next step.
- Require a valid session for a verified account before all learning activities, including direct API requests. Verification alone does not log the student in.
- Distinguish requesting email delivery from actual verification; delivery is not guaranteed.

**Traceability:** BR25, BR30; SPEC16, SPEC18, SPEC21, SPEC22; QR18. Email service and security parameters remain DEC09.

### F02 — Email-based password recovery

**Student value:** Regain account access without losing retained learning history.

- Request a recovery link through the registered, verified email address and set a new password using a valid link.
- Keep recovery reachable before login. A recovery request does not verify an unverified account or grant learning access.
- Explain invalid, expired, or already-used links and allow a new request. Request acknowledgements do not disclose whether an account exists.
- After successful reset, invalidate existing sessions and outstanding reset links, preserve history, notify the registered email, and require normal login.

**Traceability:** BR28; SPEC18, SPEC23; QR18. Mailbox access and email delivery depend on ASM11–ASM12; detailed policy remains DEC09.

### F03 — Session control and private account access

**Student value:** Control access to personal work, including on shared devices.

- Maintain login during the valid active browser session, subject to configured expiry, with a visible logout action and no "Remember me" feature.
- Restrict attempts, history, recommendations, and tutoring context to the authenticated account. Each attempt belongs to that account from creation.
- On logout or loss of access, clear private views and context, suppress pending private replies, and require fresh login before learning resumes. Ended sessions cannot regain access through old requests or back navigation.
- Clearly distinguish unsaved edits before logout can discard them. Browser closure alone is not a guaranteed logout.

**Traceability:** BR29, BR30; SPEC16, SPEC18, SPEC22; QR09, QR18. Session lifetimes and browser-close/restore behavior remain DEC08–DEC09; shared credentials remain an ASM04/GAP05 limitation.

### F04 — Reviewed exercise selection

**Student value:** Choose supported practice without having to accept a recommendation.

- Browse and select exercises from the small reviewed bank, with the original equation available in the resulting account-owned attempt.
- Offer only reviewed exercises compatible with the supported mathematical domain.
- Allow the student to select another eligible exercise independently of recommendations or tutoring use.

**Traceability:** BR01, BR14; SPEC01, SPEC14, SPEC18; QR01, QR08, QR14. Mathematical domain/content alignment remains DEC01 and ASM05.

### F05 — Step-by-step practice workspace and input guidance

**Student value:** Develop a solution in the student's own sequence while keeping previous work visible.

- Enter successive solution steps while viewing the original equation and earlier steps.
- Preserve entered text and display its interpreted equation so notation or transcription can be corrected.
- Provide supported-input instructions and examples, including guidance when an entry cannot be interpreted.
- Allow written reasoning alongside a step or tutoring question; this becomes context for the associated discussion.

**Traceability:** BR02, BR17, BR18; SPEC02, SPEC06, SPEC18; QR08, QR14. Exact notation rules remain DEC01.

### F06 — Mathematical step checking and error feedback

**Student value:** Learn whether a proposed transformation is valid and where revision is needed.

- Check a requested transition between supported equations and accept alternative valid routes without requiring a predefined solution sequence.
- Identify the exact transformation assessed and distinguish `valid`, `invalid`, `unsupported`, and `check_failed` outcomes. Pending or superseded results are not current judgments.
- Give Vietnamese feedback about validity, input limitations, or operational failure.
- When a reviewed error pattern matches, explain the observed transformation error. Otherwise, describe the failed equivalence without inventing a misconception or fixed ability label.

The proposed checking contract compares exact solution sets within the supported domain. An equivalent equation does not by itself establish understanding or validate a student's claimed explanation of the rule.

**Traceability:** BR03–BR05, BR18; SPEC02–SPEC04, SPEC18; QR01, QR13. Exact domain and reviewed error-pattern coverage remain DEC01.

### F07 — Revision-aware feedback and exercise completion

**Student value:** Correct earlier work and see progress based on the current solution.

- Revise a previous step while retaining revision history and obtain fresh assessments of affected later transformations.
- Mark dependent results out of date and prevent late results for old revisions from appearing as current feedback.
- Confirm completion only when a current, valid path connects the original equation to a supported terminal form. A correct-looking answer or a valid step after an invalid one is insufficient.
- Reassess completion after edits; revision does not erase assistance previously received.

**Traceability:** BR06, BR23; SPEC05, SPEC12, SPEC15, SPEC18; QR01, QR07, QR12, QR15. Terminal-form coverage remains DEC01.

### F08 — Contextual Vietnamese tutoring and follow-up discussion

**Student value:** Ask about the particular step or difficulty that needs explanation.

- Select a step, ask a question in Vietnamese, and continue with follow-up questions about that work.
- Use the question, optional reasoning, original equation, selected step, relevant preceding work, current checking outcomes, and available relevant history as tutoring context.
- Keep the discussion target visible and use current work and explicit corrections ahead of older interpretations.
- Bind responses to the intended request and revision; a reply about superseded work is suppressed or clearly attached to historical work.

**Traceability:** BR07, BR08, BR17; SPEC06–SPEC09, SPEC18; QR03, QR04, QR12. Provider/model selection remains DEC06; meaningful relevance and coherence require GAP02/GAP04 evidence.

### F09 — Adaptable explanations, clarification, and student corrections

**Student value:** Continue seeking understanding when the first explanation is insufficient.

- Request simpler wording, another explanation, or an analogous example about the issue under discussion.
- Ask why a supported valid transformation works and receive an explanation of the applicable rule and its use.
- Ask for clarification when unresolved ambiguity prevents a grounded answer.
- Present inferred difficulties tentatively, allow the student to correct them, and use corrections in subsequent tutoring. Missing history is not evidence of success, difficulty, or ability.

**Traceability:** BR09, BR10, BR19, BR22; SPEC04, SPEC06, SPEC08, SPEC09; QR03, QR04, QR10–QR13. Explanation quality and ambiguity handling remain GAP02/GAP04 obligations.

### F10 — Progressive assistance and student control

**Student value:** Choose how much help to receive while retaining opportunities to reason independently.

- Offer conceptual explanations and hints of increasing detail, with a worked current step or full current solution available on explicit request.
- Apply permission to the current request and context. An earlier full-solution request does not authorize unsolicited solutions later.
- Treat an analogous-example request separately from permission to reveal the current solution; clarify unclear assistance requests.
- Allow practice, checking, and revision without tutoring. Errors, time spent, or declined help do not automatically authorize more revealing assistance.

**Traceability:** BR11, BR14; SPEC08, SPEC10, SPEC14; QR05. Detailed information boundaries remain DEC02; indirect answer disclosure remains GAP03.

### F11 — Grounded worked assistance and honest limitations

**Student value:** Receive justified mathematical help or a clear explanation of why dependable help is unavailable.

- For a requested worked step or solution, connect the transformations to the stated problem and provide mathematical justification.
- Check identifiable worked sequences against their problem root and assistance permission before publication. Do not teach an invalid, unsupported, failed, or unrelated transformation as correct.
- When dependable worked assistance cannot be provided, explain the limitation and offer retry or an applicable reviewed alternative when available.
- Keep the checker's judgments authoritative for checking. A checked equation block does not verify every rule, example, or sentence in the surrounding generated explanation.

**Traceability:** BR19–BR21; SPEC08, SPEC10, SPEC11, SPEC17; QR02, QR10, QR13. Comprehensive generated-content assurance remains DEC07/GAP02–GAP03.

### F12 — Practice history and assistance records

**Student value:** Review prior work and receive support grounded in actual practice evidence.

- Retain attempted exercises, work and revisions, checking feedback, observed difficulties, tutoring exchanges, assistance permissions, delivered help, and completion outcomes.
- Distinguish completion with tutoring from completion without delivered MathCDT tutoring. Record ordinary checking feedback separately.
- Preserve delivered-assistance evidence across revisions and resumption; failed requests that never deliver help do not count as received tutoring.
- Do not equate completion without recorded tutoring with mastery, understanding, or fully unaided performance. External help and actual comprehension are not observed by these records.

**Traceability:** BR12; SPEC10, SPEC12, SPEC15, SPEC16, SPEC18; QR09, QR15.

### F13 — Save, review, and resume across visits or devices

**Student value:** Continue unfinished practice and revisit earlier solutions and discussions.

- Save consistent account-owned attempt state, including work, revisions, checking feedback, tutoring, assistance evidence, and completion state.
- Review retained attempts and resume unfinished work after login on the same or another device.
- Acknowledge durable saving only after confirmed persistence; distinguish unsaved drafts and failed saves and offer retry.
- Restore the acknowledged saved state with matching revision/result status. Recovery after client loss covers acknowledged saved work within the declared fault model.

**Traceability:** BR15, BR16; SPEC05, SPEC12, SPEC15, SPEC16, SPEC18; QR07, QR09. Storage and recovery conditions remain DEC08/ASM08.

### F14 — Explained recommendations for subsequent practice

**Student value:** Find relevant next exercises while retaining freedom to choose.

- Recommend a subsequent supported, reviewed exercise using available student-specific practice evidence and reviewed metadata.
- Explain the recommendation using actual evidence; avoid fabricated history and mastery claims.
- When evidence is absent or no matching candidate exists, offer a reviewed fallback and identify the lack of personalization evidence.
- Allow another bank exercise to be selected instead. Recommendations need not use the LLM.

The proposed simple rule policy prioritizes recognized difficulties, comparable practice after assisted completion, or reviewed progression otherwise. Its rules, tie ordering, and fallback remain subject to DEC03 review; educational benefit remains HYP03.

**Traceability:** BR13, BR14; SPEC12–SPEC14; QR16.

### F15 — Failure handling and continued practice

**Student value:** Understand interruptions and continue available work without misleading results.

- Explain checking or tutoring unavailability and offer retry or applicable reviewed assistance when available.
- Preserve editable work in the running application. A tutoring-only outage does not block viewing, revision, or checking when the remaining services are available.
- Distinguish checking failure from a mathematical judgment and persistence failure from successful saving.
- Bound requests under the configured policy and prevent late or retried responses from replacing current work or duplicating delivered-assistance records.
- When account access expires, require fresh verified-account login; failure handling does not bypass account ownership or verification.

**Traceability:** BR16, BR21, BR30; SPEC07, SPEC15–SPEC18; QR06, QR07, QR17, QR18. Deadlines and operating/recovery conditions remain DEC05, DEC06, DEC08, and DEC09.

### F16 — Usable Vietnamese account and practice interactions

**Student value:** Operate the full workflow and understand the current work and service state.

- Provide Vietnamese account-entry, verification/resend, login, recovery, logout, practice, and tutoring controls.
- Make core actions operable by keyboard, with visible focus and statuses distinguishable without relying on color alone.
- Clearly identify selected work, interpreted input, checking results, pending/failed actions, save status, and account/access status.
- Provide input examples and clear next actions when learning access or assistance is unavailable.

**Traceability:** BR04, BR18, BR25, BR28–BR30; SPEC18; QR04, QR08, QR14. Supported devices, browsers, audience, and usability thresholds remain DEC05/DEC08. General usability does not establish dyscalculia-specific suitability.

## Mathematical scope: proposed default

| Area | Proposed rule |
| --- | --- |
| Equations | One variable `x`, interpreted over the real numbers. |
| Expressions | Exact rational constants and `x`; parentheses, addition, subtraction, multiplication with at least one constant operand, and division by a nonzero constant. |
| Common notation | Forms such as `2x` and `2(x + 3)` represent multiplication. Decimal support and accepted notation must be documented; supported finite decimals denote exact rationals. |
| Outside this default | Variable products, variable denominators, powers/functions, multiple variables, and undefined division. Return a scope limitation rather than a mathematical judgment. |
| Valid transition | The predecessor and next equation have the same solution set, compared using exact arithmetic. |
| Completion | A current valid path ends with the correct isolated variable/constant form. If admitted by the reviewed bank, all-real and no-solution exercises require corresponding supported terminal forms. |

## Quality and evaluation obligations

These apply across features and remain subject to the acceptance profiles in [Quality_Requirements.md](Quality_Requirements.md). They are not additional student-facing modules.

| Concern | Required assessment | References |
| --- | --- | --- |
| Mathematical reliability | Review checking/completion classifications, alternative routes, worked mathematics, and explanatory prose separately. | QR01, QR02, QR10 |
| Tutoring usefulness and agency | Assess relevance, Vietnamese comprehension, requested adaptation, coherence, uncertainty, and disclosure at each help level. | QR03–QR05, QR11–QR13 |
| Responsiveness | Measure checking and tutoring separately under defined conditions, including failures/timeouts; time bounds remain pending. | QR06; SPEC20 |
| Usability and access | Test keyboard interaction and representative learner workflows, including students blocked by registration or email before practice. | QR08, QR14; OG1, LI2 |
| Continuity and privacy | Verify saved-state recovery, account isolation, assistance records, tutoring-only failures, and account-access protection. | QR07, QR09, QR15, QR17, QR18 |
| Recommendation suitability | Review evidence, metadata, rules, fallback behavior, and the suitability of proposed practice. | QR16 |
| Learning outcomes | Evaluate whether students understand guidance and solve later comparable exercises with less help under defined conditions. Usage and completion alone do not establish improvement. | LI3–LI4; HYP01–HYP04 |

Evaluation is part of v1 scope, but these documents do not define a student analytics dashboard or reporting application. [Failure_Modes_and_Risks.md](Failure_Modes_and_Risks.md) records the relevant failure scenarios and controls; none are claimed implemented or closed here.

## Deferred and excluded capabilities

| Capability | Boundary established by the existing documents |
| --- | --- |
| Guest learning access | Deferred beyond v1, including guest exercise selection, practice, checking, tutoring, and recommendations. |
| Temporary guest history and transfer | Deferred, including guest retention/expiry, cleanup notices, guest/account switching, and saving or transferring guest work into an account. BR24, BR26, BR27, SPEC24, and QR19 remain reserved outside v1. |
| Dyscalculia-specific adaptations or diagnostic claims | Specialized support remains a future inclusion direction under OG2/PG7; v1 does not establish diagnostic or specialized suitability claims. |
| Teacher workflows | V1 has students as its only application users; no teacher workflow is introduced. Admin and Teacher roles are defined for v2 in [v2_scope.md](v2_scope.md). |
| Persistent "Remember me" login | Excluded from v1. |
| Model training or fine-tuning | Excluded; v1 calls an existing open-source model through an API. |

Mathematics beyond the reviewed domain, other user roles, additional languages, and reporting dashboards are not established v1 features by the source documents.

## Decisions still needed

The following summarize the existing decision register in [Specifications.md](Specifications.md); they do not reopen the agreed required-account scope.

| Decision | Detail to resolve | Affected features |
| --- | --- | --- |
| DEC01 | Supported notation/domain, terminal forms, and reviewed error-pattern coverage. | F04–F07, F11 |
| DEC02 | Information allowed in explanations, each hint level, worked steps, solutions, and examples. | F09–F11 |
| DEC03 | Recommendation rules, metadata, stable tie order, and no-history fallback. | F14 |
| DEC04 | Required verified email/password accounts, account-owned attempts, recovery, session-only login, and logout are agreed; validation remains necessary. | F01–F03, F12–F13 |
| DEC05 | Initial audience, evaluation rubrics/thresholds, response-time bounds, and learner tasks. | F06–F11, F14–F16 |
| DEC06 | API provider/model, generation settings, context capacity, response contract, and provider data handling. | F08–F11, F15 |
| DEC07 | Adequate coverage of generated mathematics, prose, indirect disclosure, and reviewed fallbacks. | F09–F11, F15 |
| DEC08 | Supported client/workload environment and persistence/failure-recovery model. | F03, F07, F13, F15–F16 |
| DEC09 | Selected v1 profile: stateless HMAC sessions and email links, 12 h absolute session, 30 min reset links, log-only email, no in-app request limits. Accepted deviations are listed in [Specifications.md](Specifications.md#dec09--v1-account-security-profile); resend/recovery limits are required before real email delivery. | F01–F03, F15–F16 |

