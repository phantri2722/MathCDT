# MathCDT v1: component and data flow

## Component boundaries

| Component or boundary | Responsibility and limit |
| --- | --- |
| Student browser | Vietnamese account/practice/tutoring controls and local drafts; client-supplied identity is untrusted. |
| Accounts and learning API | Registration, verification, login, recovery, logout; server-side session and ownership checks, including before asynchronous delivery. Account entry is public. |
| Practice coordinator | Selection, revisions, completion, save/resume, and assistance evidence; a proposed grouping of the documented contracts. |
| Mathematical checker | Supported-input parsing, exact solution-set comparison, and revision-bound feedback. The LLM cannot change its judgments. |
| Tutoring adapter | Relevant account-scoped context, provider calls, request binding, deadlines, and retries. Excludes email, credentials, session evidence, and account links/tokens. |
| Publication controls | Revision, permission, and worked-sequence checks before release; comprehensive prose validation remains unresolved. |
| Recommendations | Evidence and reviewed metadata produce an explained suggestion; exercise choice remains with the student. |
| Persistence/external services | Account secrets, learning history, and reviewed content are logically separate. External email/model providers have no direct practice-store access. |

## Main data flows

1. **Account access:** verification/recovery links travel through email; normal login creates the session. The API checks every learning request. Logout/reset revokes applicable sessions and clears private views.
2. **Practice/checking:** a reviewed exercise creates an account-owned attempt. Predecessor/current revisions go to the checker; four distinct outcomes return. Edits supersede dependent judgments. Completion requires a current valid path to a supported terminal form.
3. **Tutoring:** selected work, question, checks, scoped history, presentation request, and permission become bounded model context. Candidate replies pass publication controls, reusing the checker for connected worked sequences. Access is rechecked before delivery; only published help counts as assistance received.
4. **Save/resume:** consistent attempt state is saved; only a committed write receives a durable-save acknowledgement. Resume restores that account's acknowledged state and prior assistance. Unsaved drafts have no recovery promise.
5. **Further practice:** evidence plus reviewed metadata/rules produces a suggestion or explicit no-history fallback. Completion without tutoring does not establish mastery.

Tutoring failure returns a limitation/retry while independent editing and checking continue when available. Late replies cannot replace current work; save failures cannot become successful acknowledgements.


