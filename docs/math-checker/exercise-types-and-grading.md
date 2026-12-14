# Exercise types and grading

MathCDT's STACK checker (`stack_v1`) supports nine `problem_kind` values. Five use step-by-step equivalence checking and four grade a final answer. The [development seed file](../../server/seeds/dev_exercises.sql) contains examples of all nine.

## Supported exercise types

| `problem_kind` | What students do | Example | Grading mode |
| --- | --- | --- | --- |
| `equation` | Solve equations, inequalities, and systems, including supported quadratic, rational, exponential, and logarithmic equations | `3*x-5=7` → `x=4` | Step by step |
| `evaluate` | Evaluate numeric expressions, including fractions, radicals, GCD and LCM, combinations, and factorials | `1/2+1/3` → `5/6` | Step by step |
| `expand` | Expand and simplify a polynomial | `(x+1)^2` → `x^2+2*x+1` | Step by step |
| `factor` | Factor a single-variable polynomial | `x^2-4` → `(x-2)*(x+2)` | Step by step |
| `prime_factor` | Write an integer greater than or equal to 2 as a product of primes | `360` → `2^3*3^2*5` | Step by step |
| `derivative` | Differentiate an expression in one variable | `x^3+3*x^2-5` → `3*x^2+6*x` | Final answer |
| `integral` | Find an antiderivative in one variable and include the constant of integration | `x^2` → `x^3/3+c` | Final answer |
| `vector` | Add or subtract vectors, or compute a dot product | `[1,2]+[3,4]` → `[4,6]` | Final answer |
| `set` | Find the union, intersection, or difference of sets | `union({1,2},{2,3})` → `{1,2,3}` | Final answer |

## What happens when a student submits work

1. When the attempt is created, the practice repository copies the original math expression, `problem_kind`, `assume_pos`, and optional `statement` from the exercise. The checker uses this attempt snapshot for subsequent submissions. The statement is display text. [Practice repository](../../server/src/modules/practice/repository.py)
2. The practice service loads the current preceding revisions and calls `check_stack_step`. The adapter validates syntax and expression limits for the problem type and normalizes accepted input before posting a question definition and the student's answer to STACK's `/grade` endpoint. [Practice service](../../server/src/modules/practice/service.py) · [STACK adapter](../../server/src/modules/mathematics/stack_v1.py)
3. STACK runs a potential response tree (PRT). The adapter reads its answer notes to determine the grading outcome and whether the submitted line is terminal. The practice service saves both with the step revision and its predecessor. [STACK adapter](../../server/src/modules/mathematics/stack_v1.py) · [Practice repository](../../server/src/modules/practice/repository.py)

## Step-by-step grading

For these five types, the adapter sends the original expression followed by the preceding lines and the new line as a newline-separated STACK `equiv` input. The first PRT node uses `EquivFirst` to check the chain. It uses `assume_real` by default and uses `assume_pos` for `equation` exercises authored with the positive-variable flag. A chain that passes proceeds to the second node, which checks whether the last line is in the required final form. [STACK adapter](../../server/src/modules/mathematics/stack_v1.py)

| `problem_kind` | What counts as a final answer |
| --- | --- |
| `equation` | A solved form accepted by the adapter's solved-form predicate, such as `x=4`. |
| `evaluate` | An evaluated result accepted by `EqualComAss`. Problems containing `sqrt(...)` use a separate predicate for simplified radical form. The adapter keeps answers containing unevaluated GCD, LCM, combinations, or factorials in progress. |
| `expand` | A polynomial in expanded form, checked with `Expanded`. |
| `factor` | A polynomial in factored form, checked with `FacForm` using the problem variable. |
| `prime_factor` | A product whose factors are primes or powers of primes. Repeated prime factors are also accepted. |

For example, given `3*x-5=7`, the line `3*x=12` is valid and the attempt stays in progress. Submitting `x=4` after that line gives a valid chain and satisfies the solved-form check.

## Final-answer grading

The adapter validates the submitted lines locally and sends only the latest line to STACK as an `algebraic` input. Maxima computes the expected answer from the original expression, and STACK checks the submitted answer against it. Intermediate work entered in a graded submission can receive `invalid` if it does not answer the original problem. The practice page marks these exercises with **Chấm đáp án cuối**. [STACK adapter](../../server/src/modules/mathematics/stack_v1.py) · [Practice workspace](../../web/src/features/practice/practice-workspace.tsx)

| `problem_kind` | How STACK checks the answer |
| --- | --- |
| `derivative` | Maxima computes the derivative. STACK uses `Diff` with the problem variable. |
| `integral` | Maxima computes an antiderivative and adds `c`. STACK uses `Int` with the problem variable. |
| `vector` | Maxima evaluates the operation. STACK uses `EqualComAss` to compare the resulting vector or scalar. |
| `set` | Maxima evaluates the set expression. STACK uses `Sets` to compare the result. |

A correct final answer produces `valid` with `is_terminal = true`. For `integral`, submit `x^2`'s antiderivative as `x^3/3+c` in a single graded line. If an earlier incorrect submission is still on the saved path, revise that entry or remove it if it is the last step. The practice service uses the same completion rule for both grading modes.

## Saved results and completion

| Saved outcome | Meaning |
| --- | --- |
| `valid` | The submitted work passed the mathematical check. The terminal flag indicates whether the required final form was reached. |
| `invalid` | The equivalence chain failed or the submitted final answer was incorrect. |
| `unsupported` | Input fell outside the checker’s supported syntax or limits, or STACK could not grade it as submitted. |
| `check_failed` | The checker encountered a technical problem. The current failed check can be retried. |

`evaluate_path` uses the latest saved revision at each position and the latest check for each current predecessor and step pair. Completion requires a contiguous path, a valid current check for every step, and a terminal check at the end. Editing an earlier line causes the practice service to recheck that line and the later lines in the current path. [Practice service](../../server/src/modules/practice/service.py) · [Path evaluation](../../server/src/modules/practice/path.py)

## Run the checker benchmark

With the local STACK service running, use these PowerShell commands from the repository root. The benchmark measures the Python checker adapter and live STACK endpoint. It covers correct and incorrect answers for all nine types, equivalent intermediate work for the five step-by-step types, and longer equation chains.

```powershell
$env:STACK_API_URL = 'http://127.0.0.1:3080/grade'
uv run --locked python -m evaluation.checker.benchmark --repeat 10
uv run --locked python -m evaluation.checker.benchmark --repeat 10 --workers 4
```

The report shows correctness and p50, p95, and maximum latency by type. Use `--p95-budget-ms` to enforce a latency budget on a known environment. Incorrect results and technical failures produce a nonzero exit code. [Benchmark implementation](../../evaluation/checker/benchmark.py)

Step-by-step exercises accept up to 14 student steps. The adapter sends the original problem as the first line, so 14 steps fill the deployed STACK grader's 15-line input. From step 15 onward, practice saves the submission as `unsupported` with feedback asking the student to shorten the solution. This response is produced locally, before calling STACK. The benchmark checks both sides of the boundary.

## Scope and detailed specifications

Trigonometric equations are outside the step-by-step equation scope. Supported trigonometric functions can appear in differentiation and integration exercises. See the [STACK migration notes](stack-migration.md), [Phase 1 specification](stack-phase1-spec.md), [Phase 2 specification](stack-phase2-spec.md), and [Phase 3 specification](stack-phase3-spec.md) for the supported notation and limits.
