# MATHCDT PROJECT BRIEF

## The problem the system aims to solve

Students solving the same equation can struggle for different reasons: misunderstanding a rule, applying it incorrectly, or not knowing what to do next. A worked solution may be correct yet fail to address the particular difficulty. Even a relevant explanation may need several follow-up conversations before the student understand it

## The intended value
The system aims to close the gap between receiving a mathematical answer and receiving help that actually enables learning.

## Why LLM?
| Benefit |	What it enables | Value for the student	|
| --- | --- | --- |
| **Natural-language interaction** | Student ask questions in Vietnamese usign their own words | They can express their actual difficulty without choosing from predefined questions. |
| **Contextual explanation** | The tutor responds using the selected step, preceding work, checked resutls, and the student's question	| Help addresses the point where they are stuck. |
| **Continued clarification** | Students can ask follow-up questions about the same step | They can keep working toward uderstanding when the first explanation is insufficient. |
| **Flexible teaching**	| The tutor changes wording, detail, examples, or guiding questions | Students have several ways to approach a difficult. |
| **Interpretation of expressed reasoning** | The tutor considers why the student says they chose an operation and asks clarifying questions | Feedback can address the reasoning behind an  action as well as the written result. |

## Users 
Students are the only application users in the first version. Admin and Teacher roles are defined for the next version in [v2_scope.md](v2_scope.md).

V1 requires an account with verified email and email/password login before accessing exercises, practice, or tutoring. Accounts retain personal history across visits or devices and support email-based password recovery. Sessions have no "Remember me" feature and provide visible logout. Guest access, temporary guest history, and guest-to-account saving are deferred to a later version. The detailed boundaries are recorded in [v1_scope.md](v1_scope.md).

## The basic workflow
Register -> verify email -> log in -> choose exercise -> attempt a step -> check -> discuss and revise if needed -> continue -> complete -> practise again or resume saved work -> log out. Returning students start at login.
