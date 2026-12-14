# MathCDT Behavioral Requirements

## Purpose and status

This document derives proposed student-facing **system-level behavioral requirements (REQ)** from [Goals.md](Goals.md), within [release scope](Scope.md). The statements describe what should happen for students, using concepts from their mathematics practice: exercises, solution steps, questions, assistance, choices, and practice history. The word **shall** identifies a proposed system obligation; this draft remains subject to review.

Software inputs, outputs, representations, and state transitions are specified separately in [Specifications.md](Specifications.md). [Assumptions.md](Assumptions.md) identifies the world–software relationships needed to justify these requirements. The intended argument is **ASM ∧ SPEC ⊨ REQ**; the traceability tables identify conditional arguments and remaining gaps rather than claiming that a mapping is a proof.

Goal references use the IDs in the current Goals.md. In particular, PG4 concerns learner agency, PG5 concerns mathematical reliability and clear limitations, and PG6 concerns understandability and usability. PG1 includes personalization of tutoring and subsequent practice, as established in the scope.

Student practice covers the reviewed STACK-backed exercise bank. Its nine `problem_kind` values are equations, inequalities, and systems (including quadratics, variable denominators, absolute value, exponential and logarithmic forms), numeric evaluation, polynomial expansion and factoring, prime factorization, and final-answer checks for derivatives, antiderivatives, vectors, and sets ([SPEC02](Specifications.md#spec02--input-interpretation-and-supported-domain)). A verbal `statement` on an exercise is shown to the student but is not checked, and trigonometric equations are not supported. Tutoring uses Google's hosted Gemini API. Model goals guide the behavior of the tutoring component within the whole system.

Successful checking and tutoring behaviors apply within the supported scope when the corresponding assistance is available. BR04, BR16, and BR21 define the alternative behavior for unsupported mathematics or unavailable assistance. The requirements do not assume uninterrupted service or require a mathematical judgment when no supported judgment can be made.

OG1 is the highest-priority organizational goal. The behaviors below support it through the product and student goals. OG2 and PG7 retain the agreed longer-term inclusion direction: specialized adaptations for learners with dyscalculia are deferred. Goals.md records those inclusion goals for future research.

BR01–BR23 retain their identifiers and intended subjects. BR25, BR28, BR29, and BR30 define student account access. BR24, BR26, and BR27 are deferred and their identifiers are reserved below, rather than reused for different behavior. Software-level mechanisms belong to SPEC; notably, BR08 does not specify prompt/context construction and BR20 does not specify a checker invocation. The existing actor/use-case document needs reconciliation with this revision.

## Proposed behavioral requirements

### Exercise practice and mathematical feedback

| ID | Behavioral requirement | Supporting goals |
| --- | --- | --- |
| **BR01** | The system shall allow the student to select an exercise from the reviewed exercise bank. | PG4; UG4 |
| **BR02** | The system shall allow the student to enter successive solution steps while viewing the original equation and previously entered steps. | PG2, PG4; UG2, UG4 |
| **BR03** | When checking is available and the student requests a check of a supported solution step, the student shall receive a judgment about the mathematical validity of that transformation, including supported alternative valid solution routes. | PG2, PG4, PG5; UG1, UG2, UG4 |
| **BR04** | Checking feedback shall identify the transformation being assessed and distinguish a valid step, an invalid step, mathematics outside the supported scope, and inability to provide a judgment. | PG5, PG6; UG2 |
| **BR05** | When a recognized mathematical error is detected, the system shall identify the affected transformation and explain the mathematical reason it needs revision. | PG2, PG5; UG1, UG2; MG2 |
| **BR06** | The student shall be able to revise a previous step and obtain a fresh assessment of the later transformations affected by the revision; earlier feedback shall not be represented as a judgment of the revised work. | PG2, PG4, PG5; UG2, UG4 |
| **BR18** | The system shall make supported input forms and examples available in the practice workspace and, when input cannot be interpreted, explain how the student can revise its form. | PG5, PG6; UG2 |
| **BR23** | The system shall confirm exercise completion only when the checked solution steps establish a valid solution to the original exercise within the supported domain. | PG2, PG5; UG2, UG3 |

A checking result describes the assessed path through the submitted step. The current STACK check evaluates the prefix against the original exercise, so a failed chain does not by itself identify the earliest error. A later valid transition does not repair an earlier invalid one, and unsupported or unchecked work cannot be treated as verified. Exercise completion requires a checked valid solution path from the original equation. These interpretations apply to BR03, BR04, BR06, and BR23.

### Contextual tutoring and learner control

| ID | Behavioral requirement | Supporting goals |
| --- | --- | --- |
| **BR07** | The system shall allow the student to ask questions in Vietnamese about a selected solution step and receive tutoring responses, including successive follow-up exchanges about that step. | PG1, PG2, PG6; UG1, UG2; MG1, MG4, MG6 |
| **BR08** | When the student requests tutoring, the assistance shall relate to their current question and selected work, taking account of relevant earlier discussion and available practice history. | PG1; UG1, UG2; MG1, MG3, MG6 |
| **BR09** | When the student requests simpler wording, another explanation, or an example, the system shall provide the requested form of assistance about the mathematical issue being discussed. | PG1, PG6; UG1, UG2; MG3, MG4 |
| **BR10** | When an ambiguity in the student's request or stated reasoning prevents a grounded answer, the system shall ask for clarification and use the student's clarification or correction in the subsequent response. | PG1, PG5; UG1, UG2; MG1, MG7 |
| **BR11** | The system shall provide assistance at the student's requested level of detail, including progressive hints, and reveal worked steps or full solutions only when the student explicitly requests that form of assistance. | PG3, PG4; UG3, UG4; MG5 |
| **BR17** | The system shall allow the student to include a written explanation of their reasoning with a solution step or tutoring question and use that explanation as context for the associated tutoring response. | PG1, PG4; UG1, UG4; MG1, MG3 |
| **BR19** | When the student asks why a supported valid transformation works, the system shall explain the applicable mathematical rule and its application to that transformation. | PG2, PG5; UG1; MG1, MG2, MG4 |
| **BR22** | When tutoring refers to an inferred student difficulty, the system shall present that interpretation as tentative, allow the student to correct it, and use the correction in subsequent tutoring context. | PG1, PG4, PG5; UG4; MG7 |

BR08 states the contextual relationship students should experience. The construction of software context and the handling of missing or superseded information belong to SPEC06 and SPEC07. Supplying context alone does not establish that a response is relevant or personalized; that remains a quality obligation.

An explicitly requested full solution remains available under BR11. Supporting independence does not require denying that request. The amount of information disclosed in hints and explanations must remain consistent with the assistance requested.

### Practice evidence, recommendations, and continuity

| ID | Behavioral requirement | Supporting goals |
| --- | --- | --- |
| **BR12** | For a logged-in student with a verified email address, retained practice history shall include the exercises attempted, work and revisions, checking feedback, difficulties observed, tutoring received, and completion outcomes, distinguishing completion with tutoring assistance from completion without it. | PG1, PG3; UG3; MG3, MG6 |
| **BR13** | The system shall recommend a subsequent exercise using available student-specific practice evidence and explain the evidence behind the recommendation. | PG1, PG3; UG3 |
| **BR14** | The system shall allow the student to choose another exercise instead of a recommendation and to continue practising without requesting tutoring assistance. | PG3, PG4; UG3, UG4 |
| **BR15** | A logged-in student with a verified email address shall be able to review their retained attempts across visits or devices, including the exercise, solution steps, checking feedback, and tutoring received, and continue unfinished work. | PG1, PG2; UG2; MG6 |

The recommendation mechanism need not use the LLM. BR12 records assistance rather than inferring that a completed exercise proves understanding. For this draft, completion without tutoring assistance means no tutor explanation, hint, example, worked step, or full solution was provided during that attempt; checking feedback remains recorded separately. Evaluation of fully unaided performance must specify whether checking feedback is available.

### Student accounts, access, and recovery

These are enabling requirements for access, continuity, and student control; the release requires verified-account login before learning activities. Account entry and recovery remain accessible before login.

| ID | Behavioral requirement | Supporting goals |
| --- | --- | --- |
| **BR25** | The student shall be able to register using an email address and password, verify that email address, and log in to access their retained personal practice history. | PG1, PG6; UG2 |
| **BR28** | A student who forgets their password shall be able to request recovery through their registered, verified email address and set a new password using the recovery link. If recovery cannot proceed, the system shall explain the next available action without falsely reporting success. | PG1, PG6; UG2 |
| **BR29** | The student shall be able to remain logged in during the active browser session and use a visible logout action. The application shall not offer "Remember me". After logout, that session shall no longer provide access to private practice history or tutoring conversations. | PG4, PG6; UG4 |
| **BR30** | The system shall require the student to log in to an account with a verified email address before accessing exercise selection, practice, checking, tutoring, recommendations, or personal history. If access is unavailable or expires, the student shall receive an explanation and the relevant login, verification, or recovery action. | PG1, PG5, PG6; UG2 |

An unverified account does not grant access to learning activities or retained history. Registration, email verification/resend, login, and password recovery do not require an already authenticated session. Email verification establishes access to a mailbox, not a student's legal identity or that two people sharing credentials are distinct. Closing a browser alone is not a guaranteed logout; explicit logout and session-expiry behavior are specified under SPEC22.

### Grounding and unavailable support

| ID | Behavioral requirement | Supporting goals |
| --- | --- | --- |
| **BR16** | When checking or tutoring is unavailable, the system shall notify the student, preserve the current work, and provide a retry action or available reviewed assistance. | PG5, PG6; UG2 |
| **BR20** | When the student requests a worked step or solution, the student shall receive mathematical justification linking the worked transformations to the supported problem, or a clear explanation that dependable worked assistance cannot be provided. | PG5; UG1; MG2 |
| **BR21** | A proposed worked transformation that is known to be invalid or whose validity cannot be established shall not be taught as correct; the student shall be told the limitation and offered retry or an available reviewed alternative. | PG5; UG1; MG2, MG7 |

A check of a worked transformation does not verify all prose in the surrounding explanation, the appropriateness of an example, or an inference about the student. Those qualities require separate evaluation. BR20 and BR21 do not authorize unsupported generated content to be presented as mathematically verified.

## Goal coverage and derivation boundaries

| Goal | Behavioral support in this draft | Separate assessment needed |
| --- | --- | --- |
| PG1: personalized tutor | BR07–BR10, BR12, BR13, BR15, BR17, BR22 | Relevance and suitability of adaptation |
| PG2: understanding and recovery | BR02, BR03, BR05–BR07, BR15, BR19, BR23 | Whether students understand the guidance and recover |
| PG3: independent problem-solving | BR11–BR14 | Performance on subsequent comparable exercises under specified unaided conditions |
| PG4: learner agency | BR01–BR03, BR06, BR11, BR14, BR17, BR22 | Whether the available choices provide meaningful control |
| PG5: mathematical reliability and limitations | BR03–BR06, BR10, BR16, BR18–BR23 | Checker correctness, explanation correctness, and appropriate uncertainty |
| PG6: understandable and usable product | BR04, BR07, BR09, BR16, BR18 | Vietnamese comprehensibility and usability |
| PG7 and OG2: future inclusion | Outside release scope | Research with the intended learners before defining specialized adaptations |
| UG1: understand steps and rules | BR03, BR05, BR07–BR10, BR17, BR19–BR21 | Understanding of the mathematical reasoning |
| UG2: recover and continue | BR02–BR10, BR15, BR16, BR18, BR23 | Successful recovery and continuation |
| UG3: solve independently | BR11–BR14, BR23 | Subsequent independent performance |
| UG4: work in own way and control help | BR01–BR03, BR06, BR11, BR14, BR17, BR22 | Effective choice of approach and assistance |
| MG1: interpret the question in context | BR07, BR08, BR10, BR17, BR19 | Response relevance and interpretation accuracy |
| MG2: sound mathematical content | BR05, BR19–BR21 | Correctness of generated explanations and examples |
| MG3: adapt explanations | BR08, BR09, BR12, BR17 | Suitability of adaptation to supplied evidence |
| MG4: clear Vietnamese | BR07, BR09, BR19 | Language clarity and suitability |
| MG5: support reasoning and respect help level | BR11 | Information disclosure and teaching behavior |
| MG6: coherent conversation | BR07, BR08, BR12, BR15 | Consistency across follow-up exchanges and revisions |
| MG7: appropriate uncertainty | BR10, BR21, BR22 | Unsupported assertions and uncertainty handling |

These behaviors enable evaluation of OG1's leading indicators: BR01–BR03 and BR07 provide opportunities to obtain support; BR04, BR16, and BR18 address obstacles to obtaining it; BR05–BR10 enable assistance and revision; BR12 and BR14 help distinguish assistance use during subsequent practice. The evaluation plan must still define data collection, assessment tasks, and calculations. This draft does not introduce a reporting dashboard or presume that usage establishes learning effectiveness.

BR25 and BR28 enable PG1's personal continuity and PG6's usable access; BR29 supports PG4's session control and BR30 establishes the account-access boundary. Registration and email access can obstruct OG1's reach/access objectives, so LI2 assessment must include students blocked before reaching learning support. Account counts must not automatically be treated as counts of distinct real students under LI1.

The companion [Quality_Requirements.md](Quality_Requirements.md) proposes acceptance conditions and evaluation methods for mathematical accuracy, contextual relevance, Vietnamese explanation quality, usability, response times, persistence reliability, and isolation of student records. Model selection and API integration are implementation constraints. These qualities are not replaced by the behavioral requirements above.

## Review examples

These examples illustrate the behaviors; they are not a complete acceptance test set.

- **Invalid expansion:** For `2*(x + 3) = 10` followed by `2*x + 3 = 10`, checking reports an invalid transition. The current checker reports an invalid chain, and the student can ask why, request a different explanation, and revise the step. BR05 describes the specific diagnostic feedback sought when a reviewed pattern is available (BR03–BR10).
- **Alternative route:** Dividing the original equation by 2 to obtain `x + 3 = 5` is accepted when that transformation is supported, without requiring expansion first (BR03).
- **Revision:** Changing an earlier equation makes dependent checking results out of date until reassessed; tutoring uses the corrected work (BR06, BR08).
- **Requested assistance:** A request for a hint does not authorize a full solution. An explicit full-solution request does, subject to verification of its worked transformations (BR11, BR20, BR21).
- **Uncertainty:** Ambiguous reasoning prompts clarification. An input the checker cannot support is reported as unsupported, rather than mathematically wrong (BR04, BR10).
- **Interrupted tutoring:** An unavailable LLM API produces a failure notification while retaining the student's work and providing retry or available reviewed help (BR16).
- **Subsequent practice:** The recommendation explains the relevant practice evidence. The student can select another exercise, and assistance use is recorded without equating completion with independent mastery (BR12–BR14).
- **Account prerequisite:** A student without a valid verified-account session is directed to registration, verification, or login before selecting an exercise or requesting tutoring. After login, a new attempt belongs to that account from creation (BR25, BR30).
- **Recovery and logout:** A student resets a forgotten password through their verified email, then logs in normally. After logout, back navigation and old session requests cannot expose their private work (BR28–BR29).

## Reserved guest requirements

The following identifiers retain their previous subjects for future discussion. Guest access is outside release scope.

| Reserved ID | Deferred subject |
| --- | --- |
| **BR24** | Guest access to exercise selection, practice, checking, and tutoring without login. |
| **BR26** | Temporary guest work/history and notices about its retention limits. |
| **BR27** | Explicit saving of the current guest attempt into an account after login. |

## Decisions needed for a detailed specification

[Specifications.md](Specifications.md) proposes software contracts for input interpretation, checking, tutoring, assistance control, recommendations, and retained work. Its decision register distinguishes proposed defaults from unresolved parameters. [Assumptions.md](Assumptions.md) records the external premises and validation needs. No database schema, API provider, or implementation is selected by this requirements document.
