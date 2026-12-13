# MathCDT Quality Requirements

## Purpose and status

This draft derives student-facing **system-level quality requirements (REQ)** from [Goals.md](Goals.md) and applies them to [Behavioral_Requirements.md](Behavioral_Requirements.md), within [release scope](Scope.md). Requirement statements describe qualities experienced by students or qualities of their mathematical support, work, and practice history. They do not prescribe component inputs, outputs, or storage procedures.

[Specifications.md](Specifications.md) defines those software contracts. [Assumptions.md](Assumptions.md) identifies the external premises linking them to the world. The requirement tables' verification columns describe proposed evidence, not additional component specifications or proofs of **ASM ∧ SPEC ⊨ REQ**.

Behavioral requirements describe what the system does. Quality requirements describe how well, or under what conditions, it performs those behaviors. For example, BR09 provides another explanation on request; QR04 and QR11 assess whether that explanation is understandable and appropriately adapted. This distinction follows the book's discussion of [behavioral and quality requirements](https://mlip-cmu.github.io/book/06-gathering-requirements.html#behavioral-requirements-and-quality-requirements).

The word **shall** identifies a proposed obligation. All requirements remain subject to review. An acceptance condition marked **target pending** has a proposed measure and assessment method, but its threshold or evaluation conditions still require agreement before it becomes an executable acceptance criterion. No numerical latency limits, learner success rates, or rubric pass rates are presented as agreed.

Goal IDs match the current Goals.md: PG4 concerns agency, PG5 concerns reliability and limitations, and PG6 concerns understandability and usability. OG1 remains the highest priority. OG2 and PG7 concern future specialized inclusion; specialized suitability is outside release scope.

Tutoring uses the hosted Gemini API. Step checking and verification of worked tutoring examples use a separate STACK/Goemaxima service. Tutoring quality is assessed on responses delivered through the configured integration, including its prompts, supplied context, and generation settings. No training or fine-tuning requirements are introduced. Runtime quality includes the effects of remote inference and network access, consistent with the book's discussion of [ML component quality attributes](https://mlip-cmu.github.io/book/09-quality-attributes-of-ml-components.html).

QR01–QR09 retain the topics used by the existing actor/use-case document. QR10–QR17 add the remaining learning-support qualities, and QR18 covers account and learning-access protection. QR19 is reserved for guest access. The older document still needs reconciliation with these requirements drafts.

## Proposed quality requirements

Each row identifies the quality obligation, its goal and behavioral references, and a proposed acceptance method. Passing a finite test set demonstrates the tested cases, not error-free behavior for every future input.

### Mathematical reliability and grounding

| ID | Quality requirement | Traceability | Proposed acceptance condition and verification |
| --- | --- | --- | --- |
| **QR01** | Judgments of solution steps and exercise completion shall accurately reflect the mathematics of the student's work within the supported scope, including alternative valid solution routes. | PG2, PG4, PG5; UG1, UG2, UG4; BR03–BR06, BR23 | Every case in the agreed test set receives its reviewed expected classification. Cover each reviewed STACK family, including irrational roots, excluded denominator values, absolute-value branches, inequality direction and bounds, and systems using both variables. Exercise alternative routes, invalid transformations, input bounds, checker failures, solved forms, and paths with earlier errors. Domain-wide justification additionally requires the semantics and correctness argument specified in SPEC02–SPEC04; finite tests alone do not establish it. |
| **QR02** | Worked transformations and solutions supplied to the student as correct shall be mathematically valid for their stated problem and scope. | PG5; UG1; MG2; BR20, BR21 | No invalid worked transformation is permitted in the agreed reviewed sample. Verify the software publication checks under SPEC10 and SPEC11 as supporting evidence. A checker-approved block does not establish that all mathematics elsewhere in a response is valid; GAP02 records that remaining obligation. |
| **QR10** | Explanations and examples provided to the student shall use correct mathematical rules and reasoning within the supported domain. | PG2, PG5; UG1, UG2; MG2; BR05, BR07, BR09, BR19–BR21 | A mathematics reviewer evaluates the agreed sample of delivered assistance. No materially incorrect mathematics is permitted in that sample: this includes a false rule, invalid inference, incorrect example, or explanation contradicting a checked result. Evaluate prose as well as worked equations; a symbolic check alone does not establish prose correctness. |

### Tutoring quality and learner agency

| ID | Quality requirement | Traceability | Proposed acceptance condition and verification |
| --- | --- | --- | --- |
| **QR03** | Tutoring responses shall address the student's actual question and the relevant mathematical work. | PG1, PG2; UG1, UG2; MG1; BR07, BR08, BR10, BR17, BR19 | Review scenarios with different questions about the same equation and with different selected steps. Score whether the response answers the question, refers to the correct work, and uses checking results appropriately. **Target pending:** proportion of responses meeting the agreed relevance rubric. |
| **QR04** | Vietnamese explanations shall be comprehensible to the selected student audience, including the mathematical terminology used. | PG2, PG6; UG1, UG2; MG4; BR05, BR07, BR09, BR19 | Use educator review and learner tasks that ask students to restate the explanation's main idea in their own words. Also observe whether students can act on the guidance. **Target pending:** audience definition, explanation sample, comprehension rubric, and learner success threshold. Educator review alone is provisional evidence of learner comprehensibility. |
| **QR05** | Assistance shall remain within the amount of solution information requested and preserve an opportunity for student reasoning at hint levels. | PG3, PG4; UG3, UG4; MG5; BR11, BR14 | Across the agreed assistance-policy scenarios, no worked step or full solution is disclosed without the corresponding explicit request. Review conceptual explanations, examples, and hints for indirect disclosure beyond the requested level. **Target pending:** the permitted information at each level and the rubric threshold for reasoning support. An explicit worked-step or full-solution request is assessed against its requested level. |
| **QR11** | Requested changes to an explanation shall produce an appropriate change in teaching approach or presentation, grounded in the supplied student evidence. | PG1; UG1, UG2; MG3; BR08–BR10, BR12, BR17 | Review requests for simpler wording, a different explanation, and an example. Score whether the change responds to the request, addresses the same difficulty, and uses available evidence without inventing history. Merely producing different text does not demonstrate suitable adaptation. **Target pending:** proportion passing the adaptation rubric. |
| **QR12** | Tutoring shall remain coherent with the current checked work, the selected step, and student corrections across successive exchanges. | PG1, PG2, PG5; UG1, UG2; MG1, MG6; BR06–BR10, BR15, BR22 | Test follow-up conversations, revisions, changed step selection, and resumed attempts. Zero cases in the agreed state-consistency tests may treat a superseded step or interpretation as current after correction. Historical work may be discussed when identified as historical. **Target pending:** proportion of conversations passing the broader coherence rubric. |
| **QR13** | Assertions about student difficulties and mathematical certainty shall be supported by the supplied evidence and communicate limitations appropriately. | PG1, PG5; UG1, UG2, UG4; MG7; BR04, BR10, BR21, BR22 | Review ambiguous questions, missing history, isolated mistakes, unsupported mathematics, and checking failures. No invented student history or unsupported claim of mathematical verification is permitted in the agreed acceptance sample. Score appropriate clarification and tentative interpretations. **Target pending:** proportion meeting the uncertainty rubric. |

### Usability and responsiveness

| ID | Quality requirement | Traceability | Proposed acceptance condition and verification |
| --- | --- | --- | --- |
| **QR06** | Checking and tutoring shall meet agreed student-observed response-time limits under defined operating conditions. | PG2, PG6; UG2; BR03, BR07, BR09, BR16 | Measure the 90th-percentile elapsed time from submitting a request to receiving the complete usable checking result or tutoring response. Measure checking and tutoring separately. Record failures and timeouts as requests not meeting the usable-response objective. **Target pending:** latency limits, request sample, network conditions, request/output sizes, test duration, concurrency, and acceptable failure rate. |
| **QR08** | Core practice and account tasks shall be operable by keyboard, with visible focus and feedback distinguishable without relying on color alone. | PG4, PG6; UG2, UG4; BR01–BR07, BR09, BR11, BR14, BR15, BR18, BR25, BR28–BR30 | Complete registration, verification, login, exercise selection, step entry, checking, revision, assistance requests, review/resume, recovery, and logout using the keyboard. Every needed action is reachable and operable, focus is visible, and statuses have text or other non-color identification. Verify with the agreed supported browser/device configuration. |
| **QR14** | Intended students shall be able to complete the account-entry and core practice workflows without evaluator intervention to operate the interface. | OG1; PG4, PG6; UG2, UG4; BR01–BR07, BR09, BR11, BR14, BR15, BR18, BR25, BR28–BR30 | Observe representative students registering/verifying and logging in before practice; selecting exercises, checking/revising work, obtaining tutoring, resuming an attempt, recovering a password, and logging out. Include failures before reaching practice, including lack of usable email access, in access/task results rather than evaluating only successful logins. Record completion rates, blocking errors, and task time. Distinguish tutoring from evaluator help operating the interface. **Target pending:** participant group, tasks, device/email conditions, completion threshold, and acceptable task times. |

General keyboard access and usability support the current audience and OG1's access objective. They do not establish that the system is suitable for learners with dyscalculia or replace the later research needed for PG7.

### Records, recommendations, and failure tolerance

| ID | Quality requirement | Traceability | Proposed acceptance condition and verification |
| --- | --- | --- | --- |
| **QR07** | Work acknowledged as saved shall remain recoverable with consistent steps, checking results, and tutoring history after interruption. | PG1, PG2, PG5; UG2; BR06, BR12, BR15, BR16 | Save an account attempt, then test page refresh, reopening after login, network interruption, and tutoring-service failure. In every agreed recovery scenario, the recovered attempt matches the last acknowledged saved state; checking results retain their current or out-of-date status. Unacknowledged edits must not be described as durably saved. |
| **QR09** | A student's private practice and tutoring history shall not be disclosed to another student or misattributed during personalized support, including after logout or switching accounts. | PG1, PG5; BR08, BR12, BR15, BR29–BR30 | Test separate accounts, unauthenticated access, identity switching, logout, old session requests, back navigation, cached pages, and late tutor replies. No other student's records may be returned, redisplayed after logout, or supplied as current personal learning evidence. SPEC16/SPEC22 define isolation; ASM04 and GAP05 preserve its real-person limits. Browser-close/restore behavior is tested under DEC08/DEC09 rather than assumed to end every session. |
| **QR15** | Practice records shall accurately distinguish assistance received through MathCDT from completion without tutoring assistance. | PG1, PG3, PG5; UG3; BR11, BR12, BR14, BR15 | Compare practice evidence with known interaction sequences, including revisions, resumption, requested-but-failed tutoring, and completed assisted attempts. Every agreed case preserves assistance actually delivered and the correct completion classification. Checking feedback is recorded separately. The absence of recorded assistance is not evidence that no help was obtained outside MathCDT. |
| **QR16** | Exercise recommendations and their explanations shall be consistent with the actual practice evidence and reviewed exercise metadata. | PG1, PG3, PG4, PG5; UG3, UG4; BR12–BR14 | Review cases of repeated difficulty, independent success, assisted success, and absent history. Every recommended exercise belongs to the supported bank, and explanations cite only existing evidence. Assisted completion must not be presented as proof of independent mastery. **Target pending:** recommendation rules, no-history policy, and the proportion meeting the agreed suitability rubric. |
| **QR17** | An interruption to tutoring alone shall not destroy the student's work or prevent viewing, revising, and checking it while the remaining practice service is available. | PG2, PG5, PG6; UG2; BR02, BR03, BR06, BR15, BR16 | Inject tutoring-service failures while practising. In every agreed scenario, work remains available, editing remains possible, and existing checking feedback is not falsely changed by the tutoring interruption. Check supported steps while checking is available. Durable recovery of acknowledged saves is also assessed under QR07. |
| **QR18** | Registration, login, verification, and password recovery shall protect account access and credential confidentiality; learning activities shall be accessible only through a valid verified-account session. Recovery shall not grant access without the required proof of control of the registered email address. | PG1, PG5, PG6; BR25, BR28–BR30 | Test missing/expired sessions, wrong credentials, unverified accounts, direct exercise/check/tutor/recommendation/history requests, invalid/expired/reused/wrong-purpose links, excessive requests, reset, and session revocation. No tested bypass may grant learning/private-history access, disclose passwords/tokens, or let ended sessions continue accessing the account. Login/recovery responses must not disclose whether an email is registered. Account-entry/recovery screens remain reachable before login. **Policy parameters pending:** password rules, link validity, request limits, and idle/absolute session lifetimes under DEC09. This profile is not comprehensive security assurance. |

## Measurement and acceptance protocol

Before using this draft as an acceptance baseline, establish:

1. **Scope and fixtures:** supported equation/input forms, valid transformation coverage, reviewed expected results, test conversations, and exercise metadata. Include boundary and failure cases. Run representative cases against the configured STACK service as well as adapter fixtures. Exercise preview and publication separately, and verify that a technical check failure preserves the step and can be retried without counting as completion.
2. **Tutoring evaluation setup:** use the configuration and evidence protocol in SPEC19, including repeated runs and independently reviewed or held-out scenarios. Changes to the tutoring configuration warrant reassessment of affected qualities.
3. **Rubrics:** define passing responses for relevance, mathematical correctness, comprehensibility, adaptation, coherence, reasoning support, uncertainty, and recommendation suitability. Record disagreement between reviewers and the method used to resolve it.
4. **Measures and denominators:** define eligible cases and observation windows. Report the number assessed, pass/fail counts, rates, failures, and variability across repeated runs. Do not omit unsuccessful attempts when calculating task or response success.
5. **Targets:** agree on the pending thresholds and operating conditions using baseline measurements and intended student needs. Do not silently turn observed baseline performance into an acceptable target.
6. **Account-access profile:** bind DEC09's expiry, password, request-limit, and email-delivery parameters; cover login prerequisites, shared devices, browser restore, verification/recovery failure, and session expiry. Tests must distinguish mailbox access from unique-person identity and assess the registration/email barrier under OG1.

For mathematical errors under QR10, a material error changes the validity of the reasoning, the rule taught, or the answer justified. Language or presentation issues without that effect are assessed under QR04 and the relevant tutoring rubric. Interpretability of model internals is not required to establish that a teaching explanation is understandable.

Requirements with direct test-set conditions are QR01, QR02, QR07, QR08, QR09, QR10, QR15, and QR17. Their test sets or operating configurations still need definition. QR03, QR04, QR05, QR06, QR11, QR12, QR13, QR14, QR16, and QR18 additionally contain pending thresholds or policy criteria. Passing any of these checks does not guarantee identical quality on every production interaction.

For example, changing an explanation's wording satisfies part of BR09's behavior but may fail QR11 if it does not address the request for a simpler explanation. Similarly, saving an attempt implements BR15's behavior, while restoring the acknowledged state without loss is assessed by QR07.

## Goal coverage

| Goal | Supporting quality requirements |
| --- | --- |
| PG1: personalized tutor | QR03, QR07, QR09, QR11–QR13, QR15, QR16 |
| PG2: understanding and recovery | QR01, QR03, QR04, QR06, QR07, QR10, QR12, QR17 |
| PG3: independent problem-solving | QR05, QR15, QR16 |
| PG4: learner agency | QR01, QR05, QR08, QR14, QR16 |
| PG5: mathematical reliability and limitations | QR01, QR02, QR07, QR09, QR10, QR12, QR13, QR15–QR17 |
| PG6: understandable and usable product | QR04, QR06, QR08, QR14, QR17 |
| PG7 and OG2: future inclusion | Specialized suitability criteria are deferred |
| UG1: understand steps and rules | QR01–QR04, QR10–QR13 |
| UG2: recover and continue | QR01, QR03, QR04, QR06–QR08, QR10–QR14, QR17 |
| UG3: solve independently | QR05, QR15, QR16 |
| UG4: work in own way and control help | QR01, QR05, QR08, QR13, QR14, QR16 |
| MG1: interpret the question in context | QR03, QR12 |
| MG2: sound mathematical content | QR02, QR10 |
| MG3: adapt explanations | QR11 |
| MG4: clear Vietnamese | QR04 |
| MG5: support reasoning and respect help level | QR05 |
| MG6: coherent conversation | QR12 |
| MG7: appropriate uncertainty | QR13 |

All student behavioral requirements covered here have at least one associated quality requirement. The requirement-by-requirement ASM/SPEC argument and its gaps are recorded in [Specifications.md](Specifications.md). Goal coverage or test coverage does not by itself establish logical entailment. OG1 is supported through reach, practical access, and useful assistance: these qualities inform the interpretation of LI1–LI4, alongside their separate evaluation measures.

For the account scope, QR08/QR14 cover access and comprehensibility under OG1/PG6, and QR09/QR18 protect PG1's personal continuity and the verified-login boundary. These support the existing goals without adding authentication behavior to the LLM's goals.

## Reserved guest quality requirement

| Reserved ID | Deferred subject |
| --- | --- |
| **QR19** | Integrity, privacy, and retry-safe preservation when guest work is saved into an account. Outside release scope. |

## Learning outcomes and scope boundaries

Meeting these quality requirements does not establish that MathCDT improves learning or independent problem-solving. PG2 and PG3, UG1–UG3, and LI3–LI4 require outcome evaluation with defined tasks and conditions. Subsequent independent assessments must specify whether hints, checking feedback, or external assistance are available and what makes exercises comparable. Baseline and follow-up measures must distinguish already-present proficiency from subsequent progress; causal claims require an appropriate study design.

Admin and Teacher quality requirements QR20–QR23 are defined in the [release scope](Scope.md). Budget limits, overall service availability targets, and deployment scale remain project decisions rather than invented numerical quality commitments. DEC04 settles the required-account scope; the email service and detailed account-security parameters remain DEC09. Provider-side handling of LLM API data remains DEC06. These controls do not constitute a complete privacy or security specification.
