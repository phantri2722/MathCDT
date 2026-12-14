# MathCDT AI Tutor Evaluation

See [REPORT.md](REPORT.md) for the full stakeholder evaluation across all 9 STACK `problem_kind`s, including Baseline → After-Fix comparisons and the STACK-verified problem-resolution benchmark (`94.4%` resolved with AI Tutor vs. `44.4%` with checker feedback alone).

## Suites

1. **Track 1 — Multi-Domain Helpfulness & Safety** ([multidomain_cases.json](multidomain_cases.json), [run_multidomain.py](run_multidomain.py)):
   36 clean, natural Vietnamese turns across all 9 `problem_kind`s, all 4 `help_level`s, and adversarial/safety slices.
   ```bash
   uv run --locked python -m evaluation.tutoring.run_multidomain \
     --output evaluation/tutoring/live/multidomain_after.json --min-delay-s 4.5
   ```

2. **Track 2 — Closed-Loop STACK-Verified Problem Resolution** ([resolution_cases.json](resolution_cases.json), [run_resolution.py](run_resolution.py)):
   18 unseen problems (2 per `problem_kind`) comparing `checker_only` vs. `ai_tutor` (max 3 turns, never `full_solution`), graded by live STACK.
   ```bash
   uv run --locked python -m evaluation.tutoring.run_resolution \
     --arm both --output evaluation/tutoring/live/resolution_baseline.json --min-delay-s 4.5
   ```

Both runners require local STACK (`http://127.0.0.1:3080/grade`) and `GEMINI_API_KEY`, and support `--resume <path>` for quota-safe checkpointing.

## Legacy Equation Benchmark

The original December 14, 2026 34-turn equation-only benchmark runs remain archived under [live/](live/) (`run_20261214T154134580409Z_b3c7d48b.json`, `run_20261214T154258461308Z_d87dbdd7.json`, `run_20261214T154334633465Z_730fcc14.json`).
