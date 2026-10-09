# MathCDT Requirements and Supporting Records

## 1. REQ

This section records the proposed system-level requirements for the first version of MathCDT. They are derived from the system and student goals in [MathCDT_Brief.md](MathCDT_Brief.md).

- **Behavioral requirements (BR):** what the system shall do.
- **Quality requirements (QR):** how well, or under what quality conditions, the system shall perform that behavior.

The word **shall** identifies a required system obligation. These requirements form a draft baseline; quality acceptance thresholds explicitly marked as pending still need agreement.

### Goal references

| ID | System goal |
| --- | --- |
| SG1 | Support understanding through personalized tutoring. |
| SG2 | Help learners recover from mathematical difficulties. |
| SG3 | Develop independent problem-solving ability. |
| SG4 | Make practice relevant to each learner's needs. |
| SG5 | Preserve learner agency during tutoring. |
| SG6 | Provide dependable and understandable learning support. |

| ID | Student goal |
| --- | --- |
| UG1 | I want to understand why a mathematical step works, rather than only know the answer. |
| UG2 | When I get stuck or make a mistake, I want to understand the difficulty and continue. |
| UG3 | I want to become able to solve similar problems on my own. |
| UG4 | I want to improve the areas I struggle with and make progress from my current level. |
| UG5 | I want to work in my own way and receive the amount of help I need. |

### Behavioral requirements

| ID | Requirement | Derived from |
| --- | --- | --- |
| BR01 | The system shall allow learners to select an exercise from the supported one-variable linear-equation bank. | SG4, SG5; UG4, UG5 |
| BR02 | The system shall allow learners to enter successive solution steps while viewing their preceding steps. | SG2, SG5; UG2, UG5 |
| BR03 | The system shall check submitted transformations for mathematical validity within the supported domain, including alternative valid solution routes. | SG2, SG5, SG6; UG1, UG2, UG5 |
| BR04 | The system shall distinguish valid steps, invalid steps, unsupported input, and checking failures in its feedback. | SG2, SG6; UG2 |
| BR05 | For a recognized mathematical error, the system shall identify the affected transition and explain why it needs revision. | SG1, SG2; UG1, UG2 |
| BR06 | The system shall allow learners to revise previous steps and reassess subsequent steps whose validity depends on the revision. | SG2, SG5; UG2, UG5 |
| BR07 | The system shall support Vietnamese tutoring conversations about a learner-selected step, including multiple follow-up questions about that same step. | SG1, SG2; UG1, UG2 |
| BR08 | The system shall adapt its explanation using the learner's question, relevant solution steps, checked results, available practice evidence, and responses to previous assistance. | SG1; UG1, UG2 |
| BR09 | The system shall allow learners to request simpler wording, another explanation, or a relevant example, and respond to that request. | SG1, SG5; UG1, UG5 |
| BR10 | When the learner's question or explanation is ambiguous, the system shall request clarification and allow the learner to correct its interpretation. | SG1, SG5, SG6; UG1, UG5 |
| BR11 | The system shall provide assistance in increasing detail and reveal worked steps or full solutions only following an explicit learner request. | SG3, SG5; UG3, UG5 |
| BR12 | The system shall maintain learner-specific practice evidence covering checked steps, revisions, observed error patterns, and assistance used, distinguishing assisted from unaided success. | SG1, SG3, SG4; UG3, UG4 |
| BR13 | The system shall recommend subsequent exercises using relevant skill-specific practice evidence and explain the basis of each recommendation. | SG4; UG4 |
| BR14 | The system shall allow learners to override recommendations and continue solving without requesting tutoring assistance. | SG3, SG5; UG3, UG5 |
| BR15 | The system shall save practice progress and allow learners to resume an attempt and review its steps and associated assistance. | SG2, SG4, SG5; UG2, UG4, UG5 |
| BR16 | When checking or tutoring is unavailable, the system shall communicate the failure, preserve the learner's work, and offer retry or available reviewed assistance. | SG2, SG6; UG2 |

BR08 captures personalization during the tutoring conversation. BR13 captures adaptation across exercises. Both are part of the intended system.

### Quality requirements

These requirements apply across the behaviors above. Some have concrete acceptance conditions; others require agreed evaluation targets.

| ID | Quality requirement | Derived from | Verification approach |
| --- | --- | --- | --- |
| QR01 | Mathematical checking shall accept supported valid transformations and reject supported invalid transformations throughout an agreed acceptance test set. | SG2, SG6 | Test valid alternative routes, recognized errors, and input boundaries against educator-reviewed expected results. |
| QR02 | Every generated worked transformation presented as mathematically verified shall pass the mathematical checker before being displayed as verified. | SG6 | Test generated worked steps and ensure failed or unsupported checks cannot receive a verified label. |
| QR03 | Tutoring responses shall address the learner's actual question and relevant solution context, using available evidence without presenting inferred understanding as certain. | SG1, SG6 | Review tutoring scenarios with a rubric for relevance, evidence use, and appropriate uncertainty. Acceptance threshold remains to be agreed. |
| QR04 | Vietnamese explanations shall be understandable to the selected learner group and explain unfamiliar terminology when needed. | SG1, SG6 | Educator review and learner tasks requiring students to explain the guidance and attempt the next step. Curriculum level and success threshold remain to be agreed. |
| QR05 | Initial assistance shall preserve an opportunity for the learner to reason, with the amount of solution information consistent with the assistance explicitly requested. | SG3, SG5 | Review responses for unrequested answer disclosure and test requests for each assistance level. |
| QR06 | Checking and tutoring shall respond within agreed time limits under the intended operating conditions. | SG2, SG6 | Measure response times on the selected model, hardware, network, and workload. Numerical targets remain to be agreed. |
| QR07 | Acknowledged saved work shall remain recoverable after page refresh, reopening, or a tutoring-service failure. | SG2, SG5, SG6 | Save an attempt, trigger each interruption, and verify restoration of the saved steps and assistance history. |
| QR08 | Core practice tasks shall be operable by keyboard, with visible focus and feedback that does not depend on color alone. | SG5, SG6 | Complete exercise selection, step entry, checking, revision, and assistance requests using the keyboard; inspect state labels. |
| QR09 | Learner-specific records shall remain isolated: another learner's work or tutoring history shall not be exposed or used as the current learner's personal evidence. | SG1, SG6 | Test record access and tutoring context with separate learner records. The identity mechanism remains a design decision. |

QR03, QR04, and QR06 remain draft quality requirements until their acceptance thresholds are agreed. Response-time targets should reflect the operating conditions of the selected open-source model.

### Example of the behavioral and quality distinction

For the goal of helping learners understand a step through personalized tutoring:

| Type | Requirement |
| --- | --- |
| Behavioral | The system shall respond when a learner requests another explanation of the current step. |
| Quality | That response shall address the same mathematical difficulty and satisfy the agreed explanation-quality rubric. |

Simply producing a different message does not by itself establish relevant or understandable teaching.

### Scope and evaluation notes

Satisfying these requirements does not automatically prove improved learning. Independent performance on subsequent comparable exercises remains an outcome to evaluate.

Teacher workflows are outside this requirements draft because teacher user goals are deferred. The choice to use an open-source model is an implementation constraint rather than a learning goal.

## 2. ASM

## 3. SPEC

## 4. CONSTRAINT

A constraint limits the acceptable scope or solution choices. Constraints can originate from project decisions, course rules, available resources, or deployment conditions, rather than being derived only from system and user goals.

The following four constraints define the current first-version baseline.

| ID | Constraint | Source and reason | Effect on the project |
| --- | --- | --- | --- |
| CON01 | **The first version's mathematical scope shall be limited to one-variable linear equations from a defined, reviewed exercise bank.** | The agreed initial product scope. | The checker, tutoring, and evaluation must cover this domain. Broader mathematics coverage is deferred. |
| CON02 | **The first version shall integrate an existing open-source LLM rather than develop a new foundation model.** | The agreed model-selection direction and the course-project scope. | Model selection and integration are included; training a foundation model from scratch is excluded. The particular model remains undecided. |
| CON03 | **The first version's required learner-facing language shall be Vietnamese.** | The intended learners and agreed tutoring experience. | Vietnamese interface text, explanations, and conversations are required. Additional languages are outside the current baseline. |
| CON04 | **The first version's application-user scope shall remain student-focused; teacher-facing workflows are deferred pending a separate scope decision.** | Teacher goals and application roles have not been confirmed. | Teacher accounts, classroom management, assignment workflows, and teacher reports are outside the current requirements baseline. Teachers can still review content and support evaluation. |

Deadline, budget, and computing-resource constraints are deferred until the project team discusses and confirms them. No limits for these areas are established in this document yet.

## 5. RISK
