# Math Checker Evaluation Report

## Executive Summary

We evaluated MathCDT's STACK math verification adapter ([stack_v1.py](../../server/src/modules/mathematics/stack_v1.py)) against live local STACK (`/grade`, Maxima backend) across **all 9 `problem_kind`s** using two complementary suites:
1. **Latency & Concurrency Benchmark** ([benchmark.py](benchmark.py)): 300 checks (30 cases × 10 repetitions) at 1 worker and 4 concurrent workers.
2. **Adversarial & Edge-Case Correctness Suite** ([adversarial_eval.py](adversarial_eval.py)): 45 targeted checks covering false-positive traps, equivalent non-canonical forms, multi-step chains across all 5 step-by-step kinds, and boundary/malformed inputs.

| Metric | Result | Notes |
| --- | ---: | --- |
| **Benchmark Accuracy (1 worker)** | **300/300 (100.0%)** | 270.67s total elapsed |
| **Benchmark Accuracy (4 concurrent workers)** | **300/300 (100.0%)** | 76.78s total elapsed (**3.52× throughput speedup**) |
| **False-Positive Rate on Adversarial Traps** | **0/15 (0.0%)** | Rejects extraneous roots, missing branches, `+c` omissions, `0=0`, etc. |
| **Equivalent Valid Form Acceptance** | **12/12 (100.0%)** | Accepts reordered roots/sets, commutative factors, `assume_pos`, etc. |
| **Boundary / Malformed Input Handling** | **6/6 (100.0%)** | Returns `unsupported` cleanly on 15-step limit, trig equations, `x===2`, `1/0`, blank input |
| **Multi-Step Chain Grading** | **11/12 (91.7%)** | 1 nuance: `expand` marks uncollected `x^2-3*x+2*x-6` as `terminal=True` |
| **Overall Adversarial Suite Pass Rate** | **44/45 (97.8%)** | 0 technical errors (`check_failed`) |

---

## 1. Latency & Concurrency Benchmark (300 Checks per Run)

### 1 Worker (Sequential, 270.67s elapsed)

| `problem_kind` | OK | p50 (ms) | p95 (ms) | max (ms) |
| --- | ---: | ---: | ---: | ---: |
| `equation` | 60/60 | 1,211.2 | 4,519.6 | 4,547.5 |
| `evaluate` | 50/50 | 774.5 | 970.1 | 979.6 |
| `expand` | 30/30 | 813.2 | 1,016.3 | 1,024.3 |
| `factor` | 30/30 | 907.6 | 1,056.4 | 1,060.3 |
| `prime_factor` | 30/30 | 829.0 | 868.6 | 875.2 |
| `derivative` | 20/20 | 658.3 | 709.8 | 710.3 |
| `integral` | 20/20 | 633.0 | 645.9 | 677.8 |
| `vector` | 30/30 | 558.3 | 597.4 | 600.4 |
| `set` | 30/30 | 567.1 | 597.7 | 614.2 |

- **14-line equation submission (at step limit) p95**: `4,547.5 ms`
- **15-line equation submission (over step limit, local guard) p95**: `0.0 ms`

### 4 Concurrent Workers (76.78s elapsed)

| `problem_kind` | OK | p50 (ms) | p95 (ms) | max (ms) |
| --- | ---: | ---: | ---: | ---: |
| `equation` | 60/60 | 1,352.4 | 5,128.9 | 5,266.2 |
| `evaluate` | 50/50 | 878.1 | 1,150.3 | 1,279.6 |
| `expand` | 30/30 | 919.1 | 1,161.6 | 1,163.2 |
| `factor` | 30/30 | 1,022.3 | 1,209.3 | 1,211.9 |
| `prime_factor` | 30/30 | 935.7 | 1,009.6 | 1,040.5 |
| `derivative` | 20/20 | 737.4 | 808.1 | 816.6 |
| `integral` | 20/20 | 712.8 | 744.8 | 745.4 |
| `vector` | 30/30 | 633.4 | 674.4 | 699.2 |
| `set` | 30/30 | 631.3 | 678.9 | 684.5 |

- **14-line equation submission (at step limit) p95**: `5,266.2 ms`
- **15-line equation submission (over step limit, local guard) p95**: `0.0 ms`

---

## 2. Adversarial & Edge-Case Correctness Suite (45 Cases)

Raw output: [adversarial_results.json](adversarial_results.json)

| Category | Passed | Total | What Was Tested |
| --- | ---: | ---: | --- |
| `false_positive_trap` | **15** | 15 | Extraneous denominator roots (`4/(x-5)=8` → `x=5`), missing negative/abs branches, reversed inequality sign, `0=0` broadening, missing `+c`, wrong trig sign, `(x-4)^2` for `x^2-16`, `sqrt(27)+sqrt(3)` → `sqrt(30)`, `1/5+1/6` → `2/11`, dot product as vector, union/intersection swaps, missing prime factor, missing product-rule term |
| `equivalent_valid` | **12** | 12 | Reordered roots/sets, commutative factors, `(1/3)*x^3+c`, `assume_pos=True`, rationalized radical, linear system, exponential/log (`logbase`), quadratic inequality, vector subtraction, set difference |
| `boundary_unsupported` | **6** | 6 | Malformed syntax (`x===2`), 15-step over-limit chain, `prime_factor` as equation (`360=...`), out-of-scope trig equation, division by zero (`x=1/0`), whitespace input |
| `multistep_chain` | **11** | 12 | Full multi-step chains across `equation` (3 steps), `evaluate` (2 steps), `expand` (2 steps), `factor` (2 steps), and `prime_factor` (3 steps) |

---

## 3. Strengths & Weaknesses

### Strengths
- **Zero false positives (`0/15`)**: Mathematically invalid traps (extraneous roots, lost solutions, `0=0` broadening, missing `+c`) are reliably rejected as `invalid`.
- **100% accuracy on standard & equivalent forms**: `300/300` on both 1-worker and 4-worker benchmarks and `12/12` on non-canonical valid equivalents.
- **Fast typical latency & clean concurrency**: `0.56s–1.21s` median latency across all 9 types, `3.52×` speedup under 4 concurrent workers with zero failures, and instant (`0.0 ms`) local rejection when exceeding the 14-step chain limit.

### Edge-Case Nuances & Weaknesses
1. **`expand` terminal check accepts uncollected like terms (`chain_exp_1`)**: On `(x+2)*(x-3)`, submitting the intermediate expansion `x^2-3*x+2*x-6` returns `status="valid", terminal=True` instead of `terminal=False`. STACK's `Expanded` answer test checks that products of sums are expanded, without requiring like terms (`-3*x+2*x`) to be combined into `-x`. This is mathematically sound (the expression is equivalent and expanded), but instructors/demos expecting students to finish combining like terms should note this behavior.
2. **Long-chain `equation` tail latency**: A 14-line `equation` equivalence chain takes `~4.5s` p95 (`~5.3s` under 4 workers), whereas typical 1–3 step submissions take `~0.6s–1.2s`.

---

## Reproduce

```bash
STACK_API_URL=http://127.0.0.1:3080/grade uv run --locked python -m evaluation.checker.benchmark --repeat 10 --workers 1
STACK_API_URL=http://127.0.0.1:3080/grade uv run --locked python -m evaluation.checker.benchmark --repeat 10 --workers 4
STACK_API_URL=http://127.0.0.1:3080/grade uv run --locked python -m evaluation.checker.adversarial_eval --output evaluation/checker/adversarial_results.json
```
