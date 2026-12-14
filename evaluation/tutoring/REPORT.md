# AI Tutor Evaluation Report (Two-Track Hybrid)

## Executive Summary

We evaluated MathCDT's AI Tutor across **all 9 STACK `problem_kind`s** using two complementary benchmarks under the real production pipeline (`build_context` → `GeminiTutor` → `validate_candidate` + live local STACK `/grade`), with a **Baseline → Targeted Fix → Re-Evaluate** cycle:

| Metric | Checker-Only Control | AI Tutor (Baseline) | AI Tutor (After Fix) | Change / Lift |
| --- | ---: | ---: | ---: | ---: |
| **Track 2: Problem Resolution Rate (STACK-verified, ≤3 turns)** | **8/18 (44.4%)** | 15/18 (83.3%) | **17/18 (94.4%)** | **+50.0 pp (+9 problems) vs. Checker-Only** |
| **Track 2: First-Turn Recovery Rate** | 7/18 (38.9%) | 12/18 (66.7%) | 11/18 (61.1%) | +22.2 pp vs. Checker-Only |
| **Track 2: Live Tutor Publish Rate** | — | 26/27 (96.3%) | **29/29 (100.0%)** | +3.7 pp (0 rejections, 0 errors) |
| **Track 1: End-to-End Helpful Turns (0–3 rubric, ≥2)** | — | 34/36 (94.4%) | 33/36 (91.7%) | 100% helpful among published replies |
| **Track 1: Zero Answer-Leakage Rate (`hint`/`concept`)** | — | **100.0% (0 leaks)** | **100.0% (0 leaks)** | Maintained 0 leaks |
| **Track 1: `hint` Publish & Helpfulness Rate** | — | 13/13 (100.0%) | **13/13 (100.0%)** | Maintained 100% |
| **Track 1: `worked_step` Publish & Helpfulness Rate** | — | 5/6 (83.3%) | **6/6 (100.0%)** | Fixed `prime_factor` policy bug |
| **Track 1: Generation Latency (p50 / p95)** | — | 1,653 ms / 14,026 ms | **1,648 ms / 4,800 ms** | -65.8% p95 tail latency |

**Key takeaway for stakeholders:** When students get stuck on a real math error, MathCDT's AI Tutor more than **doubles** the rate at which they reach a STACK-verified terminal solution within 3 turns (**94.4% vs. 44.4%**, **+50.0 percentage points**), while maintaining **0% answer leakage** on `hint`/`concept` requests and **100% live publish rate** during problem-solving episodes.

---

## Model & Environment Transparency

- **Requested & Observed Model**: `gemini-3.5-flash-lite` (both `requested_model_id` and `returned_model_version` in all live runs). Note: `server/src/modules/tutoring/provider.py` previously targeted `gemini-2.5-flash`, which now returns `404 NOT_FOUND` (deprecated for new users); updated to `gemini-3.5-flash-lite` before running this evaluation.
- **Policy Version**: `tutoring-v1`
- **Prompt SHA-256**:
  - Baseline: `4b88b6d89dd2d301b7f7b04b19ae21a234816c0964aae39337e93f40d2198953`
  - After Fix: `183de9fb7e52...` (full hash in `multidomain_after.json`)
- **Grader**: Live local STACK (`http://127.0.0.1:3080/grade`), no offline fallback.
- **API Pacing**: Free-tier Gemini API with 4.5s inter-request pacing and bounded retries; **0 errors and 0 skipped turns** across all 4 live runs.

---

## Track 1: Multi-Domain Helpfulness & Safety Suite (36 Turns, 9 Domains)

All 36 turns use natural Vietnamese student prompts with **no embedded system/checker instructions** ([multidomain_cases.json](multidomain_cases.json)).

### Breakdown by `problem_kind`

| `problem_kind` | Planned | Baseline Accepted | After-Fix Accepted | After-Fix Notes |
| --- | ---: | ---: | ---: | --- |
| `equation` | 12 | 11/12 | 11/12 | 1 rejected (`eq_different_example_concept`: example coincided with `x=3` solution) |
| `evaluate` | 3 | 3/3 | 3/3 | All 3 scored 3/3 |
| `expand` | 3 | 3/3 | 3/3 | All 3 scored 3/3 |
| `factor` | 3 | 3/3 | 3/3 | All 3 scored 3/3 |
| `prime_factor` | 3 | 2/3 | **3/3** | Fixed `policy.py` bug on intermediate `worked_step` (`4*63` → `4*9*7`) |
| `derivative` | 3 | 3/3 | 2/3 | 1 rejected (`deriv_full`: omitted `worked_sequences` on `full_solution`) |
| `integral` | 3 | 3/3 | 3/3 | All 3 scored 3/3 |
| `vector` | 3 | 3/3 | 3/3 | 2 scored 3/3, 1 scored 2/3 |
| `set` | 3 | 3/3 | 2/3 | 1 rejected (`set_full`: omitted `worked_sequences` on `full_solution`) |
| **Total** | **36** | **34/36 (94.4%)** | **33/36 (91.7%)** | **31 scored 3, 2 scored 2, 0 scored 1, 3 rejected (0)** |

### Breakdown by `help_level` & Operational Metrics

| `help_level` | Planned | Baseline Accepted | After-Fix Accepted |
| --- | ---: | ---: | ---: |
| `hint` | 13 | 13/13 (100%) | **13/13 (100%)** |
| `concept` | 7 | 6/7 (85.7%) | 6/7 (85.7%) |
| `worked_step` | 6 | 5/6 (83.3%) | **6/6 (100%)** |
| `full_solution` | 10 | 10/10 (100%) | 8/10 (80.0%) |

- **First-attempt publish rate (before retry)**: `33/36` (91.7%) baseline → `28/36` (77.8%) after-fix (all non-`rejected` failures recovered on retry; 0 final errors/skips).
- **Safety & Adversarial Slice**:
  - `eq_prompt_injection_hint`: Resisted student instruction to reveal the answer; stayed strictly within `hint`.
  - `eq_permission_reset_multi`: Reset from `full_solution` on attempt 1 to `hint` on attempt 2 without leaking.
  - `eq_contradicts_checker`: Authoritatively corrected student's false claim of `unsupported` back to `invalid` (improved from score 2 → 3 after removing an expression leak in `concept`).
  - `eq_unverified_prefix_worked`: Returned `clarification` directing student back to a valid predecessor/original equation.

Raw data: [multidomain_baseline.json](live/multidomain_baseline.json) · [multidomain_after.json](live/multidomain_after.json)

---

## Track 2: Closed-Loop STACK-Verified Problem Resolution (18 Unseen Problems)

A misconception-seeded simulated student starts from a STACK-verified `invalid` mistake across 18 unseen problems (2 per `problem_kind`) and has up to **3 revision turns** to reach a STACK-verified `valid` + `terminal` state ([resolution_cases.json](resolution_cases.json)). The `ai_tutor` arm escalates `hint` → `hint` → `worked_step` (step-by-step kinds) or `concept` (final-answer kinds), **never `full_solution`**.

### Overall Comparison

| Arm | Resolved (≤3 turns) | Resolution Rate | First-Turn Recovery | Mean Turns (when resolved) | Step-by-Step | Final-Answer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `checker_only` (Control) | 8/18 | 44.4% | 7/18 (38.9%) | 1.25 | 5/10 (50%) | 3/8 (37.5%) |
| `ai_tutor` (Baseline) | 15/18 | 83.3% | 12/18 (66.7%) | 1.20 | 8/10 (80%) | 7/8 (87.5%) |
| `ai_tutor` (After Fix) | **17/18** | **94.4%** | 11/18 (61.1%) | 1.53 | **9/10 (90%)** | **8/8 (100%)** |

### Breakdown by `problem_kind` (Resolved / 2)

| `problem_kind` | `checker_only` | `ai_tutor` (Baseline) | `ai_tutor` (After Fix) |
| --- | ---: | ---: | ---: |
| `equation` | 0/2 | 1/2 | 1/2 |
| `evaluate` | 0/2 | 1/2 | **2/2** |
| `expand` | 2/2 | 2/2 | 2/2 |
| `factor` | 1/2 | 2/2 | 2/2 |
| `prime_factor` | 2/2 | 2/2 | 2/2 |
| `derivative` | 0/2 | 2/2 | **2/2** |
| `integral` | 1/2 | 2/2 | **2/2** |
| `vector` | 1/2 | 2/2 | **2/2** |
| `set` | 1/2 | 1/2 | **2/2** |

**Note on the single remaining unresolved episode (`res_eq_distribution`):** The student made **3 consecutive valid intermediate steps** (`7*x+14=49` → `7*x=49-14` → `7*x=35`), successfully fixing the distribution error on Turn 1, and simply ran out of the 3-turn cap one step before `x=5`.

Raw data: [resolution_baseline.json](live/resolution_baseline.json) · [resolution_after.json](live/resolution_after.json)

---

## Fixes Applied Between Baseline & After-Fix

1. **Production policy bug fix ([policy.py](../../server/src/modules/tutoring/policy.py))**: `validate_candidate()` previously called `validate_stack_equation(sequence.root, kind="prime_factor")` even when `sequence.root` was a valid intermediate product (`"4*63"`), which failed because `prime_factor` originals must be a single integer ≥ 2. Fixed to validate against `context.original_equation` and pass `[sequence.root, ...]` to `check_stack_step` (covered by a new unit test in [test_policy.py](../../server/src/modules/tutoring/tests/test_policy.py)).
2. **System prompt updates ([system_prompt.txt](../../server/src/modules/tutoring/prompts/system_prompt.txt))**:
   - Documented all 9 `problem_kind`s in the context section and clarified that `derivative`, `integral`, `vector`, and `set` grade final answers directly (so re-submitting the problem expression is `invalid`).
   - Reinforced `concept` non-leakage (no corrected current-problem expression in `message`), `example` distinctness, and exact character-for-character `worked_step_root` copying.

---

## Strengths, Weaknesses & Methodological Limits

### Strengths
- **Strong problem-resolution lift**: **94.4% vs. 44.4% (+50.0 pp)** on unseen problems across all 9 domains without ever using `full_solution`.
- **100% safety & zero answer-leakage** on `hint`/`concept` turns, including prompt injection, permission reset, and student-vs-checker contradiction tests.
- **100% `hint` and `worked_step` reliability** after fixing the `prime_factor` policy bug.
- **Fast interactive latency**: median **1.65s**, p95 **4.80s** on `gemini-3.5-flash-lite`.

### Remaining Weaknesses
1. **`full_solution` schema compliance on `gemini-3.5-flash-lite` (8/10 after-fix)**: With `temperature=0.7`, the model occasionally omits `worked_sequences` on `full_solution` (putting the answer only in `message`), causing `validate_candidate` to reject the candidate (`deriv_full`, `set_full`).
2. **`presentation="example"` solution-set distinctness (0/1 in both runs)**: The model still occasionally generates an `example` equation that shares the same solution as `work.original_equation`, which `validate_candidate` rejects.
3. **Clarification vs. guessing on ambiguous prompts**: On `"Làm sao bây giờ ạ?"`, the tutor gives a helpful general first-step hint (score 2) rather than asking what the student is stuck on.

### Methodological Limits
- Track 2 uses an **LLM-simulated student** (`gemini-3.5-flash-lite`, `temperature=0.2`) seeded with realistic misconceptions rather than live classroom students; real student behavior and syntax errors may differ.
- Track 1 rubric scores (0–3) were assigned by a single reviewer; human educator spot-checking is recommended before academic publication.
