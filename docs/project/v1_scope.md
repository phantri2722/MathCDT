# MATHCDT V1 SCOPE


| Area | Agreed first-version scope |
| --- | --- |
| **User and Language** | Students, Vietnamese. |
| **Student accounts and access** | Register with email and password, verify the email, and log in before exercise selection, practice, checking, tutoring, recommendations, or personal-history access. Registration, verification, login, and recovery are accessible before login. |
| **Account recovery** | Reset a forgotten password using a recovery link sent to the registered, verified email address. |
| **Sessions and shared devices** | Keep login within the active browser session, with no "Remember me" feature. Provide visible logout; after logout the ended session cannot access private history or tutoring. Browser-close behavior must be validated for the supported environment; closing the browser is not a substitute for logout. |
| **Tutor Model** | Google's hosted Gemini API, using `gemini-2.5-flash` for the first tutor version. Text-only interaction; no local model, training, or fine-tuning. The free tier is used for current experiments, subject to project access and quota. |
| **Exercises**	| A small, reviewed exercise bank with clearly defined supported input. |
| **Skills** | Solving linear equation |
| **Practice workspace** | Enter, check, and revise solution steps while viewing previous work. |
| **Mathematical checking** | Accept supported valid routes, identify invalid steps, and distinguish unsupported input. |
| **AI tutoring** | Discuss a selected step, answer follow-up questions, simplify explanations, and provide examples. |
| **Assistance control** | Progressive help, with worked steps or full solutions available on explicit request. |
| **Personalization** | Adapt tutoring to current work and recommend subsequent exercises using simple practice records. |
| **Saved progress** | Each attempt belongs to the authenticated account from creation. Students can retain and resume attempts and review steps and tutoring history across visits or devices. Unacknowledged edits are not represented as durably saved. |
| **Evaluation** | Assess mathematical reliability, explanation usefulness, and subsequent independent performance. |

## Deferred to a later version

Guest access to exercises, practice, checking, tutoring, and recommendations; temporary guest attempts/history; guest-specific expiry, cleanup, and notices; guest/account switching; and explicit saving or transfer of guest work into an account are outside v1. They are future scope, not implementation or acceptance obligations for this version.

Admin and Teacher roles are likewise outside v1; they are defined in [v2_scope.md](v2_scope.md).

The v1 workflow is: **register → verify email → log in → practise and receive tutoring → save/resume → log out**. Returning students start at login. Registration/email access is a potential barrier under OG1 and must be included in usability and successful-access evaluation.
