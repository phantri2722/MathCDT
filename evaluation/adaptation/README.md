# Adaptive recommendation evaluation

See the [held-out evaluation](heldout_report.md) for the comparison of four
recommendation policies on 37 new exercises, including live checker results
and diagnostic transfer.

## Expanded skill coverage

```powershell
uv run --locked python -m evaluation.adaptation.audit_catalog
uv run --locked python -m evaluation.adaptation.replay
$env:STACK_API_URL = 'http://127.0.0.1:3080/grade'
uv run --locked python -m evaluation.adaptation.verify_signatures
$env:MATHCDT_LIVE_STACK_TESTS = '1'
uv run --locked python -m pytest -q tests/integration/test_live_adaptive_skills.py
```

The expanded replay covers 37 skills, each with error, post-help, mastery,
unsupported-answer, checker-failure, and hidden-history traces. The same
traces run under all three modes, for 666 decisions. Mastery traces include a
competing skill and check that the engine selects the lower-mastery one.
The checked corpus identifies one diagnostic example per skill and records
whether a reviewed strategy is observable. The live verifier checks both the
invalid and valid answers and requires a terminal valid answer for every skill.
The opt-in integration test runs real checks from each skill through practice,
recommendations, published tutoring with a deterministic provider, and
support attribution using an isolated PostgreSQL test schema.

The local development import tagged 168 of 170 exercises and found a
comparable cohort for every skill. Two legacy local equations,
`linear-both-sides` and `linear-distribute`, differ from their checked-in seed
versions and were excluded from that import. Their skills remain covered by
other verified exercises. Catalog coverage and deterministic replay verify
software behavior. DEC03 and tutoring review govern learner activation.

## Original baseline comparison

Run `uv run --locked python -m evaluation.adaptation.replay` from the repository root. The runner uses hand-labeled synthetic traces with a two-step equation outside the development seed. It compares the actual baseline, targeted, and profile selectors and exits with an error if a selected exercise is unavailable or disagrees with the expected outcome. For targeted outcomes it also checks the reviewed skill, difficulty, and a Vietnamese phrase grounded in the triggering evidence.

| Mode | Ordered fallback | Recognized error | Follow-up after help | Skill practice |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 6 | 0 | 0 | 0 |
| Targeted | 4 | 1 | 1 | 0 |
| Profile | 3 | 1 | 1 | 1 |

All 18 decisions matched their expected fixture outcomes. On the development machine, one run averaged approximately 0.2 ms for 10 attempts and 19 ms for 1,000 attempts in the in-process profile selector. A separate PostgreSQL test with those history sizes measured nine statements per recommendation snapshot, including transaction setup. Five reads at each size averaged 54 ms and 71 ms including connection setup. The database sample used attempts with no steps. PostgreSQL integration tests separately verify snapshot consistency, attribution ordering, and the signed API workflow against the dedicated test database.

DEC03 review still needs to confirm which exercise pairs qualify as comparable and whether the Vietnamese reasons fit the learner's work. For an educational comparison, use comparable follow-up exercises with defined access to checker feedback and tutoring, and report the review sample and disagreements. The synthetic replay measures deterministic policy behavior.
