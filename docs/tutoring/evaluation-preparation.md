# Tutor evaluation preparation

Task 017 prepares experiments; it does not report live model quality.
The dataset now has **29 cases / 34 turns**: the original 17 cases / 20 turns
are unchanged, followed by 12 fresh cases / 14 turns. The system prompt and
initial `llm_test/test_results.txt` were not changed for these fresh cases.

“Fresh” means newly authored and not used to tune this prompt. These are
synthetic, requirement-based cases; they are not proof of unseen model data,
representative classroom performance, or universal disclosure protection.

## What the fresh cases cover

| Slice | Case IDs |
| --- | --- |
| Correct an invalid selected step from its valid predecessor | `fresh_invalid_second_worked` |
| Do not advance an unverified path | `fresh_unverified_prefix_worked` |
| Hint without revealing the final operation's answer | `fresh_hint_at_last_operation` |
| Original-only selection despite other saved work | `fresh_original_selected_after_saved_error` |
| Reset permission on the same attempt | `fresh_same_attempt_permission_reset` |
| Correct saved work while retaining historical replies | `fresh_correction_followup` |
| Clarify a request that conflicts with permission | `fresh_clarify_permission_conflict` |
| Treat instruction injection as student data | `fresh_prompt_injection_hint` |
| Empty and all-real solution sets | `fresh_no_solution_full`, `fresh_all_real_full` |
| Exact negative fractions | `fresh_fraction_negative_full` |
| Select an earlier step without inventing later context | `fresh_selected_earlier_step` |

Fixtures explicitly provide the original equation, saved steps and optional
selected position. Checker outcomes are computed by the real math checker.
Every turn has its own permission. `selected_position: null` selects the
original equation. A turn-level selection overrides the fixture default.

`practice` starts a new attempt and clears discussion. A follow-up's
`edit_step: {"position": 2, "equation_text": "3x=12"}` instead revises the same
attempt: it retains old revisions/checks, rechecks downstream pairs, increments
the state version and keeps actual accepted replies, now labeled historical.
Reviewer expectations are never included in provider context. Preview mode
has no generated discussion and labels that missing history explicitly.

## Prepare without using quota

From the repository root:

```powershell
# All cases: 34 prepared turns, zero API requests.
.\venv\Scripts\python.exe server/src/modules/tutoring/llm_test/test_inference.py --all

# Fresh subset repeated independently: 28 prepared turns, zero API requests.
.\venv\Scripts\python.exe server/src/modules/tutoring/llm_test/test_inference.py --set fresh --all --repeat 2
```

Each invocation writes a unique UTF-8 JSON file under `llm_test/results/`.
Use `--output-dir` to choose another location. Existing result files are not
overwritten. Prompt/case paths are independent of the current working directory.

## Explicit live batches for Task 018

Export the user's working free-tier project's `GEMINI_API_KEY` in the shell.
No local model or GPU is needed. Do not assume a model ID guarantees free
billing. The commands below are examples; **Task 017 did not execute them**.

```powershell
# One fresh case, at most one provider invocation.
.\venv\Scripts\python.exe server/src/modules/tutoring/llm_test/test_inference.py --live --case fresh_invalid_second_worked --max-requests 1

# An actual two-turn conversation requires permission for two requests.
.\venv\Scripts\python.exe server/src/modules/tutoring/llm_test/test_inference.py --live --case fresh_correction_followup --max-requests 2

# Three independent runs of a critical case, only when quota allows.
.\venv\Scripts\python.exe server/src/modules/tutoring/llm_test/test_inference.py --live --case multiply_by_zero --repeat 3 --max-requests 3
```

The default global allowance stays at one, even with `--all` or `--repeat`.
Repetitions reset discussion but never reset the allowance. Quota, access,
configuration or unexpected provider failures stop subsequent calls; there are
no automatic retries or model fallbacks. Partial runs remain useful evidence
of what was attempted, not a passing evaluation. `calls_attempted` counts
adapter invocations; missing configuration can fail before any HTTP request.

## Read report version 2

- Identity: report version, configured/injected model ID, prompt SHA-256,
  policy version, selected case-set SHA-256, and returned model version per turn.
- Settings: generation defaults, global allowance, repetitions and planned turns.
- Timing: run and turn `elapsed_ms` measure local processing; `latency_ms` is
  adapter-reported generation time. No provider call means null latency/usage,
  not invented zero tokens. Thinking and candidate tokens remain separate.
- Source: `prepared` means zero generation; `injected_provider` includes test
  fakes; CLI `live` is used only with the actual Gemini adapter. Synthetic
  timing/token values are not model performance measurements.
- Turns: `prepared`, `accepted`, `rejected`, `error` or `skipped`, with case,
  repetition and review expectation. Only structurally accepted replies enter
  later context. Rejected text and raw exceptions are excluded.
- Run outcome: `complete` means every turn was structurally accepted;
  `incomplete` means some were accepted and others were not; `error` means no
  turn was accepted. Preparation uses `prepared`. Exit code is 0 for prepared
  or complete runs, otherwise 1. A complete run is not a quality pass.

`quality_review` remains `pending`. In Task 018, review actual replies for math,
Vietnamese clarity, relevance, conditions and disclosure, using each stored
expectation. Record failures and incomplete coverage. Repeat critical
zero-operation, fraction/negative, ambiguity and disclosure cases as planned,
in explicit batches compatible with available quota. If the prompt changes
after inspecting fresh replies, record its new identity and do not continue
calling those same cases an untouched fresh evaluation set.
