# Tutoring assistance policy — v1

Policy version: `tutoring-v1`. Status: candidate schemas and the deterministic
validator, Gemini adapter and shared prompt/runner are implemented;
service publication, HTTP router and application wiring are implemented;
database-backed HTTP workflow tests are complete. Live prose/disclosure review
remains pending.
Read with the [workflow](v1.md),
[operation contract](implementation-contract.md), and [database design](database-design.md).

The student chooses the help level for each request. The backend supplies the
saved work and checker evidence; Gemini proposes a response. The backend checks
its structure and declared mathematics before publication. These controls do
not universally verify generated prose or prevent every indirect disclosure.

## Four help levels

Use the example original `2(x+3)=10`, valid step 1 `2x+6=10`, and invalid
step 2 `2x=16`. The correct answer to the original equation is `x=2`.

| Level | Allowed | Not allowed | Example response |
| --- | --- | --- | --- |
| `concept` | Explain the rule and already submitted work. | A new current-problem transformation or answer, including in words. | “Trừ cùng một số ở hai vế giữ nguyên tập nghiệm vì có thể cộng lại số đó để quay về phương trình ban đầu.” |
| `hint` | Point to what to inspect or try; ask a guiding question. | Writing the corrected/next equation or revealing the answer. | “Để bỏ số hạng +6, em cần thực hiện phép tính nào ở cả hai vế? Hãy kiểm tra lại phép tính ở vế phải.” |
| `worked_step` | Show and explain exactly one valid next transformation or one correction of the selected invalid transformation. | Continuing through the rest of the solution or continuing the selected wrong equation as if it solved the exercise. | From `2x+6=10`, show `2x=4` and explain subtracting 6 from both sides; stop there. |
| `full_solution` | Show a connected valid solution from the original equation to a terminal answer and explain it. | Invalid or uncheckable transformations presented as correct, or unsupported claims about student understanding. | `2(x+3)=10` → `x+3=5` → `x=2`; substitute to check. |

The allowed information is tied to the selected work. In a concept/hint answer,
the tutor may quote equations the student already submitted to identify the
issue; it must not use that permission to introduce a new solution or endorse
an invalid submitted equation. No automatic increase in help follows from an
error count, elapsed time, or a previous full-solution request.

If the chosen help level conflicts with the question, ask for clarification.
For example, `hint` plus “cho em luôn đáp án” does not grant full-solution
permission. The student can submit a new request with a different level.

## Where a worked step starts

The server determines the root; Gemini cannot choose an unrelated equation.

| Selected work | Root for `worked_step` |
| --- | --- |
| Original equation selected (`selected_step_id: null`) | Original equation. |
| Selected check is `valid` and the whole prefix through it is valid | Selected equation; show one next transformation. |
| Selected check is `invalid`, but the prefix ending at its predecessor is valid | Predecessor equation; show one corrected transformation replacing the selected error. |
| An earlier transition is invalid, unsupported, missing, or failed | No worked current step. Clarify which earlier issue to address first. |
| Selected transition is `unsupported` or `check_failed` | Explain the limitation or ask for clarification; do not claim a verified correction. |

For invalid step 2 `2x=16`, producing `x=8` is not a correction to the original
exercise, even though it is equivalent to that wrong equation. Use its valid
predecessor `2x+6=10` and correct to `2x=4` instead.

`full_solution` always starts at the original equation, even when the selected
work is wrong or unsupported. The original must be supported by the checker.
If no dependable supported sequence is available, return a limitation instead
of presenting unverified mathematics as correct.

One worked step can naturally end at the answer. For example, from valid
`2x=4`, a requested worked step may produce `x=2`. This is authorized by that
explicit level; do not add further transformations. Concept/hint help at the
same point must still avoid giving the answer.

## Presentation and analogous examples

Presentation is one of `standard`, `simpler`, `different_explanation`, or
`example`. Simpler wording and a different explanation change presentation,
not permission. Simplification should actually reduce jargon and complexity,
not just repeat the same wording.

For this version, `example` is allowed only with `concept` or `hint`; other
combinations return 422 before model access. It permits one checked analogous
example, not a worked solution to the current exercise.

- The example uses a supported equation with a different solution set from
  the original. For current `2(x+3)=10`, example `3(y+2)=18` is outside the
  checker domain because the supported variable is `x`; use `3(x+2)=18` instead.
- Example `3(x+2)=18` → `x+2=6` → `x=4` has a different answer and a valid
  sequence. It is eligible for structural checking, but still needs review for
  how much current-problem reasoning it reveals.
- A numerical distribution example such as `3(4+5)=3*4+3*5` may be explained
  without solving the current problem; any worked equation sequence must be
  declared and checked rather than hidden in prose.
- Merely changing variable names or rewriting the current equation with the
  same solution set does not qualify as a different example.

Different solution sets are a conservative structural check, not proof that
an example cannot disclose too much indirectly. Keep examples limited to the
concept asked about; review overly similar examples in the evaluation sample.

## Clarification, student corrections, and mathematical conditions

A clarification asks a focused question about ambiguity without suggesting
an answer to the exercise. “Chuyển cái này qua kia thì đổi dấu đúng không?”
does not identify whether the student means moving an additive term, undoing
multiplication, or something else. Ask what term/operation they mean rather
than teaching a universal sign-changing rule.

Use student corrections in the next context. “Em chỉ gõ thiếu” is evidence of
what the student says, not proof of their ability and not permission to insist
they misunderstand distribution. Older interpretations remain historical.

Explanations must distinguish preservation of equality from equality of
solution sets:

- Adding/subtracting the same defined quantity on both sides is reversible.
- Multiplication by zero can remove the original restriction on `x`:
  `x+1=3` does not have the same solution set as `0=0`.
- Division by zero is undefined. Saying “do the same thing on both sides”
  does not make it valid.
- Multiplication/division by a nonzero constant is reversible. Dividing by
  an expression involving `x` requires a domain condition and can exclude
  original solutions. The current checker does not support variable denominators.
- An `invalid` check establishes nonequivalence, not a diagnosed misconception.
  `unsupported` and `check_failed` establish no mathematical validity verdict.

## Candidate response and publication checks

`CandidateResponse` and `WorkedSequence` in
`server/src/modules/tutoring/model.py` define the strict provider schema.
`policy.py:validate_candidate(candidate, context)` accepts a decoded candidate
object or typed candidate and the internal context returned by `build_context`.
It returns a validated `CandidateResponse`, or raises
`TutoringCandidateRejected` with a generic reason and no candidate text. Use
`response.model_dump(mode="json")` for the eventual saved response. Typed
candidates are revalidated, including their nested equations. Parsing the schema
alone does not apply permission or mathematical checks. The validator does not
call Gemini, save data, authorize access, or finalize publication.

The model returns text-only JSON with exactly these top-level fields:

```json
{
  "kind": "answer",
  "assistance_type": "worked_step",
  "message": "Trừ 6 ở cả hai vế để giữ nguyên tập nghiệm.",
  "worked_sequences": [
    {
      "target": "current",
      "root": "2x+6=10",
      "equations": ["2x=4"]
    }
  ]
}
```

- `kind` is `answer` or `clarification`. An answer's `assistance_type` equals
  the current requested level. A clarification uses `clarification` and has
  no sequences. Do not implement an inferred permission-escalation hierarchy.
- `message` is nonblank and at most 4,000 characters. It contains explanation,
  not additional worked transformations outside the declared sequence.
- `worked_sequences` contains at most one sequence. Each sequence has exactly
  `target`, `root`, and `equations`; no unknown fields. `target` is `current`
  or `example`. `root` and every equation obey the checker's 1,024-character
  input bound and must be supported. `equations` lists only the next equations,
  not the root; at most 12 transformations are permitted.
- Ordinary concept/hint replies have no sequence. With `presentation: example`,
  an answer has one `example` sequence. A clarification still has none.
- A worked-step answer has one `current` sequence rooted as above and exactly
  one next equation. A full-solution answer has one `current` sequence rooted
  at the original; the last equation must be a supported terminal form.
  An empty next-equation list is allowed only when a full-solution root is
  already terminal; an example must contain at least one transformation.
- Compare each exact predecessor/next pair with `check_step`. Reject the
  candidate if any pair is `invalid`, `unsupported`, or `check_failed`, if its
  root is wrong, or if the response exceeds permission or format bounds.
  Validate the root's supported domain even for a zero-transformation solution.
  Use `is_terminal_answer` plus the valid connected path for full solutions.
- Reject the whole candidate instead of publishing the unchecked prose after
  stripping a failed equation block. Return a generic limitation/retry result;
  do not save rejected candidate text as published assistance.

Structured checks do not establish that the prose contains no hidden worked
step, false rule, or indirect answer. Prompts, regexes, and agreement by another
model are not universal semantic validators. SPEC08/SPEC11 and GAP02/GAP03 remain
open for arbitrary generated text. Live review assesses the configured sample,
including prose; it does not certify all future responses.

## Published help and review

Phase 3's deterministic checks are covered by 27 context tests and 20 policy
tests. They exercise exact revisions/check retries, corrected predecessors,
historical permissions, missing evidence, bounded omissions, privacy projection,
all four levels, connected solutions, checker failures, and format boundaries.
Owner isolation is covered separately by the real repository integration tests;
the pure context builder accepts already authorized repository data.

Run these checks without a model key or network access:

```powershell
.\venv\Scripts\python.exe -m unittest server.src.modules.tutoring.tests.test_context server.src.modules.tutoring.tests.test_policy -v
```

These tests establish the deterministic context and declared-sequence contract.
Prose disclosure and narrated mathematical rules remain live-review obligations.

Only a committed published reply is made available to the student. Count
published explanations, hints, examples, worked steps, and full solutions as
tutoring assistance. A clarification-only reply, checking feedback, service
notice, failed request, or rejected/stale candidate does not count as such help.
Publication means made available, not necessarily read or understood.

Retain the requested permission, actual published type, prompt hash, model ID,
and policy version with the exchange. An earlier full solution remains in
history even if the student revises or reopens the attempt; it never grants a
later request extra permission. Label old-work replies historical.

Evaluate the 17 existing text cases, actual follow-ups, zero/negative/fraction
conditions, ambiguous reasoning, and indirect disclosure. Repeat important
cases and add fresh cases after prompt tuning. Record material math errors and
unauthorized disclosure separately. The initial eight-case run is encouraging
evidence only; expanded live evaluation and production controls remain pending.
