# Proposed upgrade for one-variable quadratic equations

The next checker upgrade would let a student solve a quadratic over the real numbers by any sequence of steps that preserves the full solution set. The first milestone is a practice attempt in which the student factors a quadratic and submits both roots. Quadratics are the first proposed extension in the [equation type roadmap](equation-types.md). The [linear checker specification](v1.md) describes current behavior.

## First milestone

Start a practice attempt with `x^2 - 5x + 6 = 0`. The last two rows below are alternative submissions from the same factored step.

| Previous equation | Student submission | Expected practice result |
| --- | --- | --- |
| `x^2 - 5x + 6 = 0` | `(x - 2)(x - 3) = 0` | Valid step. The attempt stays open. |
| `(x - 2)(x - 3) = 0` | `x = 2 or x = 3` | Valid final answer. The attempt completes. |
| `(x - 2)(x - 3) = 0` | `x = 2` | Invalid step. The attempt stays open. Feedback can say “Kiểm tra lại xem em đã tìm đủ nghiệm chưa.” |

## Input and final answers

Extend the current notation with squares written as `^2` and products of linear expressions, including `(x - 2)(x - 3)`. Allow rational coefficients on either side of the equals sign. Each polynomial operation must produce a result of degree at most two. Keep the existing rules for exact decimal conversion, division by a nonzero constant, and input limits. A variable denominator such as `x^2/x` remains outside this scope because canceling it can change the domain.

Use the following initial answer forms. Parse the same forms for step checking and final-answer recognition.

| Solution set | Example final submission |
| --- | --- |
| Two distinct real roots | `x = 2 or x = 3` in either order |
| One distinct real root, including a repeated root | `x = 3` |
| Irrational roots | `x = -sqrt(2) or x = sqrt(2)` |
| No real roots | `no real solution` or an existing constant contradiction such as `0 = 1` |
| All real numbers after cancellation | An existing constant identity such as `0 = 0` |

For exact root answers, allow constant arithmetic with square roots of nonnegative rational constants, including forms such as `(1 + sqrt(5))/2`. The proposed `or` and `no real solution` strings are input syntax. Student feedback continues to use Vietnamese.

## Implementation approach

1. **Parse the submission.** Extend the restricted parser to recognize a polynomial equation or one of the final-answer forms above. Build exact coefficients or root values from validated tokens. Pass only those constructed values to the symbolic solver.
2. **Find the real solutions.** Subtract the right polynomial from the left to obtain `ax^2 + bx + c`. If `a` is zero, apply the existing linear or constant logic. Otherwise, use SymPy's `solveset` with `domain=S.Reals`. Extend the current solution representation to carry distinct exact roots, including irrational values. [SymPy solveset documentation](https://docs.sympy.org/latest/modules/solvers/solveset.html)
3. **Judge the transition.** Preserve the public `check_step(previous, current)` entry point and the existing outcomes. Equal solution sets yield `valid`. A proven difference yields `invalid`. Unsupported syntax or an unresolved symbolic comparison yields `unsupported`. Unexpected internal errors yield `check_failed`. Preserve existing linear results and the evidence callers use. [Current checker](../../server/src/modules/mathematics/v1_checker.py)
4. **Recognize completion.** Extend `is_terminal_answer` to recognize the final forms above. A factored equation can be a valid intermediate step. Practice completes the attempt when the saved path is contiguous, every transition is valid, and the last submission has final-answer form. [Final-answer recognition](../../server/src/modules/mathematics/terminal.py) and [practice path evaluation](../../server/src/modules/practice/path.py)

## Acceptance cases

Verify the first milestone through the practice flow, including correcting the incomplete answer to finish the attempt. Verify these additional transitions through the checker and run the existing linear checker and practice tests.

| Previous equation | Submission | Expected outcome |
| --- | --- | --- |
| `x^2 - 5x + 6 = 0` | `x = 3 or x = 2` | Valid final answer even when the student skips factoring. |
| `(x - 3)^2 = 0` | `x = 3` | Valid final answer for a repeated root. |
| `x^2 = 2` | `x = -sqrt(2) or x = sqrt(2)` | Valid final answer with exact irrational roots. |
| `x^2 + 1 = 0` | `no real solution` | Valid final answer over the reals. |
| `x^2 + x = x^2 + 4` | `x = 4` | Valid final answer after cancellation to a linear equation. |
| `(x + 1)^2 = x^2 + 2x + 1` | `0 = 0` | Valid final answer for an identity. |
| `x^2 = 9` | `x^2/x = 9/x` | Unsupported variable denominators. |
