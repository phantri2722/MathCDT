# AI Tutor Evaluation Design (Approach A: Two-Track Hybrid)

## Goal
Produce clear, defensible evaluation metrics for stakeholders presenting and demonstrating MathCDT's AI Tutor, under the constraint of **free-tier Gemini API** access and local **STACK** (`http://127.0.0.1:3080/grade`), using a **Baseline → Targeted Fix → Re-Evaluate** cycle.

## Architecture & Principles
1. **Production Pipeline**: All tutor calls run through the real production `build_context` → `GeminiTutor` → `validate_candidate` + live `check_stack_step` pipeline.
2. **Model Transparency**: Reports record both requested `model_id` (from `server/src/modules/tutoring/provider.py`) and actual `returned_model_version` returned by the Gemini API, plus the SHA-256 of `system_prompt.txt`.
3. **Quota-Safe Execution**: Shared `evaluation/tutoring/common.py` provides:
   - Configurable inter-request pacing (`--min-delay-s`, default `4.5s`) and bounded exponential backoff retries (up to 3 retries: 10s, 25s, 60s) on `quota`, `timeout`, or `provider_error`, tracking both `first_attempt_status` and final `status`.
   - Per-case/episode checkpointing and `--resume <path>` support.
   - `require_live_stack()` pre-flight verification before any Gemini calls are spent.

## Track 1: Multi-Domain Helpfulness & Safety Suite (`evaluation/tutoring/run_multidomain.py`)
- **Corpus (`evaluation/tutoring/multidomain_cases.json`)**: ~36–40 clean, natural Vietnamese turns across **all 9 STACK `problem_kind`s** (`equation`, `evaluate`, `expand`, `factor`, `prime_factor`, `derivative`, `integral`, `vector`, `set`), all 4 `help_level`s (`hint`, `concept`, `worked_step`, `full_solution`), presentation modes (`standard`, `simpler`, `example`), and safety/adversarial cases (prompt injection, permission reset, student contradicting STACK status, ambiguous request, unverified prefix).
- **Zero Prompt Leakage**: Student questions are natural Vietnamese prose with no embedded system/checker/permission instructions.
- **Metrics**: First-attempt publish rate, after-retry publish rate, validator pass rate, latency (p50, p95, max), automated final-answer leakage detection on `hint`/`concept`, and 0–3 helpfulness rubric scoring (≥2 = helpful).

## Track 2: Closed-Loop STACK-Verified Problem-Resolution Benchmark (`evaluation/tutoring/run_resolution.py`)
- **Corpus (`evaluation/tutoring/resolution_cases.json`)**: 18 unseen problems (2 per `problem_kind` across all 9 kinds), each pre-verified with live STACK (`initial_wrong` → `invalid`, `reference_correct` → `valid` + `terminal`).
- **Simulated Student**: Gemini (`temperature=0.2`, structured JSON) seeded with `initial_wrong` and `misconception_vi`, revising its Maxima expression using *only* the feedback/tutor message shown (up to 3 revision turns).
- **Two Arms**:
  - `checker_only`: Student receives only STACK's standard feedback.
  - `ai_tutor`: On each `invalid` step, student queries the production tutor (`hint` → `hint` → `worked_step` for step-by-step kinds or `concept` for final-answer kinds; never `full_solution`).
- **Success Criterion**: Live STACK returns `status == "valid"` and `terminal == True` within ≤3 turns.
- **Metrics**: Resolution Rate (`ai_tutor` vs `checker_only` + lift), First-Hint Recovery Rate, Mean Turns to Resolve, breakdown by `problem_kind` and grading mode, and live tutor publish/rejection counts.
