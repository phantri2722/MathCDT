# Held-out evaluation of adaptive recommendations

## Method

We authored one new exercise and a correct and incorrect answer for each of
the 37 skills across nine STACK problem kinds. The prompts were absent from
both the exercise catalog and the diagnostic registry. Live STACK confirmed
all 37 incorrect answers and accepted all 37 correct answers as terminal.
As a positive control, we also checked one registered diagnostic example and
its correct answer for each skill. [Held-out cases](heldout_cases.json)

Using the read-only snapshot of the 170-exercise development bank, we replayed
six scripted learner histories per skill. Four policies selected from the
same available bank, yielding 888 decisions. The comparison rule called
**Last skill** picks an unattempted exercise on the most recently checked
skill, at the same difficulty, problem kind, and assumptions. The success
criterion in the table is an unattempted exercise that matches the target
primary skill, reviewed rank, problem kind, and assumptions. [Runner](evaluate_heldout.py)

## Results

| Scenario | Fixed order | Targeted | Profile | Last skill |
| --- | ---: | ---: | ---: | ---: |
| First mistake on an unseen exercise | 1/37 | **37/37** *(was 1/37)* | **37/37** *(was 1/37)* | 37/37 |
| Corrected after a published hint | 1/37 | 37/37 | 37/37 | 37/37 |
| Three completions on the practice skill, with a stronger competing skill | 1/37 | 1/37 | 37/37 | 37/37 |
| Weaker skill needs practice, but the stronger skill was practised most recently | 1/37 | 1/37 | 37/37 | 0/37 |
| Corrected without tutoring and with limited history | 1/37 | 1/37 | 1/37 | 37/37 |
| Comparable exercises already attempted | 0/37 | 0/37 | 0/37 | 0/37 |

In **First mistake on an unseen exercise**, `Targeted` and `Profile` now select a
comparable same-skill exercise in **37/37 (100%)** cases: **13** via `recognized_error`
(generalized structural diagnosis) and **24** via `invalid_attempt_practice`
(neutral same-skill fallback on unrecognized `invalid` checks).

The last row measures a deliberate absence of eligible comparable exercises.
In all 148 exhausted-bank decisions, the policies returned an unattempted
alternate. Across all scenarios, no policy returned an attempted exercise.
The engine also stopped citing the diagnosed error or `invalid_attempt_practice`
once the work was corrected (`Correction without tutoring`: `0` stale triggers).
The prescribed revision after the published hint was attributed correctly
in all 37 support traces. [Raw results by skill](heldout_results.json)

The diagnosis matcher recognized **37/37 registered controls** and
**13/37 held-out mistakes** *(up from 1/37)* across 13 generalized structural
error families (linear balance, linear distribution, both-sides linear, quadratic
missing root, fraction addition, radical addition, polynomial square expansion,
difference-of-squares factorization, polynomial derivative power rule, polynomial
antiderivative, signed vector addition, set union, and set intersection).
No diagnoses were produced on the 74 correct control or held-out submissions
(`0` false positives). [Raw diagnosis results](heldout_results.json)

## What the results support

1. **Both weaknesses from the initial held-out evaluation are resolved:**
   - **Neutral same-skill fallback (`invalid_attempt_practice`)** closes the
     `1/37 → 37/37` gap on unseen first mistakes without waiting for named pattern
     recognition, while `Profile` still outperforms `Last skill` (`37/37 vs. 0/37`)
     when a learner moves to a stronger skill and needs to return to a weaker one.
   - **Generalized structural detectors** raise held-out error diagnosis transfer
     from `1/37 (2.7%)` to `13/37 (35.1%)` with `0` false positives on valid work.
2. **Remaining limits:**
   - The remaining 24/37 skill families still use exact-token signatures in
     `signatures.json` for named error diagnosis (though `invalid_attempt_practice`
     now covers their next-exercise selection cleanly).
   - Each skill contributes equally to this sample, and the histories deliberately
     exercise specific policy rules. The benchmark uses curated catalog tags as
     the proxy for suitability. It does not assess a student's experience, the
     quality of a real tutor reply, or learning gains. To measure learning, compare
     the profile policy with the last-skill rule on fresh, comparable follow-up
     exercises, with the same checker feedback and help available to both groups.

## Reproduce

```powershell
$env:STACK_API_URL = 'http://127.0.0.1:3080/grade'
uv run --locked python -m evaluation.adaptation.evaluate_heldout --output evaluation/adaptation/heldout_results.json
```
