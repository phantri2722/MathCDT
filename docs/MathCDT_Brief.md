# MathCDT Project Brief

This document records the current understanding of MathCDT: the problem, intended users, role of LLMs, and system and user goals. The initial product focuses on Vietnamese-language practice with one-variable linear equations. Its central capability is a personalized AI tutor that responds to each learner's solution steps, questions, and evolving understanding.

## 1. The Problem the System Aims to Solve

Students can encounter different difficulties while solving the same mathematics problem. Some struggle to understand a rule, others make mistakes when applying it, and others cannot determine what to do next. Support needs to address the particular point where each student is stuck.

A correct answer, a worked solution, or a single explanation may leave the student's specific question unanswered. Even after receiving help, a student may need simpler wording, a different example, or several follow-up explanations before being able to continue.

The main difficulties MathCDT aims to address are:

- **Locating and understanding mistakes:** students may know their final answer is wrong without knowing which transformation caused the problem or why it is invalid.
- **Obtaining understandable explanations:** an explanation may assume knowledge the student does not yet have or use a representation that does not help them.
- **Recovering and continuing independently:** students need assistance that helps them take the next step, with control over how much of the solution is revealed.
- **Receiving suitable follow-up practice:** difficulties observed during one attempt should inform what the student practises next.

For example, consider `2(x + 3) = 10`. One student may submit `2x + 3 = 10` and ask why both terms must be multiplied by 2. Another may correctly expand the brackets but ask why subtracting 6 must affect both sides. A third may choose to divide both sides by 2 first. Each student needs support relevant to their own work and questions, and the system should accept supported alternative valid routes.

**Problem statement:** MathCDT aims to address the difficulty of obtaining timely, understandable, step-specific mathematics support by providing a personalized AI tutor that helps learners understand mistakes, continue solving, and practise according to their observed needs.

These difficulties are design hypotheses to validate with intended learners. Improved understanding, independent performance, and error recovery are intended outcomes that require evaluation.

## 2. The Users of the System

### Primary users: students

The proposed initial audience is Vietnamese lower-secondary students who have encountered one-variable linear equations and need additional support or practice. The exact grade and curriculum alignment remain to be confirmed.

Students use MathCDT to:

- Select an exercise or accept a recommendation.
- Enter and revise solution steps in a persistent practice workspace.
- Check a step and understand feedback about the transformation.
- Ask the AI tutor questions about their current work.
- Request simpler explanations, alternative examples, or further clarification.
- Choose how much assistance to receive, including explicitly requesting worked steps.
- Review previous attempts and continue with suitable practice.

Students should be supported according to evidence from their interaction, rather than placed into fixed ability categories. A single mistake, a slow response, or a request for help does not establish low ability or a persistent misconception. The tutor's interpretation should remain open to correction by the student.

### Teachers and mathematics educators: stakeholders with a possible user role

Teachers and tutors have a clear supporting role in reviewing exercises, instructional explanations, curriculum suitability, and evaluation tasks. This contribution does not itself require a teacher account or a teacher-facing application.

A teacher-facing role remains a scope decision. If MathCDT is used for classroom practice, a possible purpose is to help teachers identify where students need further instruction. For example, two students may complete the same exercise, while only one can do so without substantial assistance. Reviewed evidence from steps, recurring errors, and assistance use could help a teacher choose an individual intervention or a topic to revisit in class.

Teacher reports, assignment management, and classroom workflows are potential extensions, rather than confirmed requirements. Students remain the primary users of the personalized tutoring experience.

Support specifically intended for learners with dyscalculia is also a possible future direction and requires research and evaluation with those learners and relevant educators.

## 3. Why the System Uses an LLM

MathCDT uses an LLM to support flexible, personalized teaching through conversation. Learners can ask questions in Vietnamese, explain their chosen operation, and request another explanation when the first one does not help. The tutor needs to respond to the meaning of these questions in the context of the learner's work.

### Adaptation within a problem and within a step

The same problem can require different tutoring conversations for different students. The LLM should use the current equation, previous steps, checked results, the student's questions, and relevant practice history to tailor its response.

For a single step, a student may ask:

- "Why do I need to multiply both terms?"
- "Can you explain that more simply?"
- "Can you show another example?"
- "Why must I do the same operation on both sides?"
- "Can I solve it using a different method?"

The tutor should answer the specific question and adjust its explanation based on the student's replies. It may change the wording, example, level of detail, or amount of guidance. A student may need several exchanges about the same step before continuing. Progressive hints provide a useful structure for assistance, while the conversation allows support beyond a fixed sequence of messages.

This personalization is an intended behavior to evaluate. The LLM does not directly know the student's capabilities; it builds a provisional understanding from observable evidence and should ask for clarification when necessary.

### Adaptation across exercises

Personalization also continues across attempts. Recent independent success, repeated difficulties, and assistance use can inform exercise recommendations and future tutoring context. Success with substantial help should remain distinguishable from success without help.

Recommendations should explain their basis and remain optional. The initial recommendation logic can be simple and rule-based; using an LLM for conversation does not require every adaptive decision to be made by the model.

### Mathematical grounding

The LLM and mathematical checker have complementary responsibilities:

- **The mathematical checker** establishes whether supported transformations are valid and distinguishes invalid mathematics from unsupported input.
- **The LLM tutor** interprets questions and optional explanations, then provides contextual Vietnamese teaching grounded in the checked work.
- **Reviewed instructional content** supplies dependable hints and a fallback when generated assistance cannot be validated.

The LLM is therefore chosen for its ability to conduct responsive tutoring conversations and vary explanations. Mathematical correctness must remain grounded in verification within the supported domain. Evaluation should examine whether students understand the assistance, recover from errors, and later solve comparable exercises independently.

## 4. System and User Goals

### Goals and requirements

Goals describe the desired outcomes and why they matter. Requirements specify the behavior or constraints needed to support those outcomes. Goals can be expressed as high-level requirements, but this brief keeps them separate from detailed requirements so that features and implementation choices remain justified by their purpose.

This distinction is consistent with [goal-oriented requirements engineering](https://webperso.info.ucl.ac.be/~avl/files/RE01.pdf), which develops requirements from the objectives a system should achieve.

### System goals

System goals describe the outcomes MathCDT is intended to help achieve.

| ID | System goal | Desired outcome |
| --- | --- | --- |
| SG1 | **Support understanding through personalized tutoring.** | Learners receive assistance suited to their current understanding and specific difficulty, including when solving the same problem as other learners. |
| SG2 | **Help learners recover from mathematical difficulties.** | Learners understand an error or obstacle well enough to revise their reasoning and continue solving. |
| SG3 | **Develop independent problem-solving ability.** | Learners can apply what they understand to subsequent comparable problems with less assistance. |
| SG4 | **Make practice relevant to each learner's needs.** | Learners spend their practice effort addressing observed difficulties and progressing when ready. |
| SG5 | **Preserve learner agency during tutoring.** | Learners retain control over their solution approach, the assistance they receive, and their practice choices. |
| SG6 | **Provide dependable and understandable learning support.** | Learners can make progress using mathematically sound assistance whose meaning and limitations they understand. |

These are intended outcomes to evaluate, rather than claims of demonstrated effectiveness. In particular, completing an exercise with AI assistance does not establish independent understanding. Evaluation of SG3 should include performance on subsequent comparable exercises without hints. Measurable success criteria will be defined during evaluation planning.

### User goals: students

User goals describe what students want to accomplish from their own perspective.

| ID | Student goal | Related system goals |
| --- | --- | --- |
| UG1 | **I want to understand why a mathematical step works, rather than only know the answer.** | SG1, SG6 |
| UG2 | **When I get stuck or make a mistake, I want to understand the difficulty and continue.** | SG1, SG2 |
| UG3 | **I want to become able to solve similar problems on my own.** | SG3 |
| UG4 | **I want to improve the areas I struggle with and make progress from my current level.** | SG4 |
| UG5 | **I want to work in my own way and receive the amount of help I need.** | SG5 |

The overlap between user and system goals is intentional. User goals express the learner's motivation; system goals describe how the product intends to serve it. These proposed user goals should be validated with intended learners.

### Example: deriving requirements from goals

| Level | Example |
| --- | --- |
| **User goal** | I want to understand why my expansion is wrong so I can continue. |
| **System goal** | Help learners understand errors and recover from them (SG2). |
| **Supporting requirement** | When a supported expansion error is detected, the system must identify the affected transformation and provide relevant feedback. |
| **Supporting requirement** | The learner must be able to ask follow-up questions and request another explanation about that transformation. |

Providing a chat interface, saving solution steps, and using an open-source LLM are features or implementation choices. They support goals but are not themselves the desired learning outcomes. The requirements above illustrate the distinction; they do not constitute a complete requirements specification.

## 5. Goal Categories Deferred for the First Version

### Organizational goals

MathCDT is currently a course project focused on designing and evaluating a student tutoring experience. Commercial objectives such as revenue, profitability, or market growth are outside the current scope, so this brief does not define a separate set of organizational goals yet.

Organizational goals are not necessarily financial; they can include educational, institutional, or research objectives. Those could be defined later if a school, university, or other organization adopts the system and introduces its own objectives. For now, the brief focuses on product outcomes and student needs.

### Model goals

The first version is intended to integrate an existing open-source model. The current scope does not include developing a new model, so a separate set of model development or training goals is deferred. The specific model and its evaluation criteria remain to be determined.

Using an open-source model does not eliminate the need to evaluate its suitability. Vietnamese explanation quality, mathematical correctness of generated assistance, responsiveness to questions, and operational performance still need assessment. These will inform model selection and implementation requirements supporting the system goals. If fine-tuning or model development becomes part of the project, explicit model goals should be defined then.

### Teacher user goals

Students are the confirmed primary users. A teacher-facing workflow has not yet been selected, and teachers can contribute as content reviewers and evaluation stakeholders without using a dedicated application. Formal teacher user goals are therefore deferred until a concrete teacher task and its value have been validated.

If classroom use is added, a candidate teacher goal is: **I want to understand where my students need further instruction so I can target my teaching.** This remains a possible future goal, rather than a commitment to teacher accounts, reports, assignments, or classroom management in the first version.
