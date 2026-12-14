# Adaptive recommendation evaluation

Run `uv run --locked python -m evaluation.adaptation.replay` from the repository root. The runner uses hand-labeled synthetic traces with a two-step equation outside the development seed. It compares the actual baseline, targeted, and profile selectors and exits with an error if a selected exercise is unavailable or disagrees with the expected outcome. For targeted outcomes it also checks the reviewed skill, difficulty, and a Vietnamese phrase grounded in the triggering evidence.

| Mode | Ordered fallback | Recognized error | Follow-up after help | Skill practice |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 6 | 0 | 0 | 0 |
| Targeted | 4 | 1 | 1 | 0 |
| Profile | 3 | 1 | 1 | 1 |

All 18 decisions matched their expected fixture outcomes. On the development machine, one run averaged approximately 0.2 ms for 10 attempts and 19 ms for 1,000 attempts in the in-process profile selector. A separate PostgreSQL test with those history sizes measured nine statements per recommendation snapshot, including transaction setup. Five reads at each size averaged 54 ms and 71 ms including connection setup. The database sample used attempts with no steps. PostgreSQL integration tests separately verify snapshot consistency, attribution ordering, and the signed API workflow against the dedicated test database.

DEC03 review still needs to confirm which exercise pairs qualify as comparable and whether the Vietnamese reasons fit the learner's work. For an educational comparison, use comparable follow-up exercises with defined access to checker feedback and tutoring, and report the review sample and disagreements. The synthetic replay measures deterministic policy behavior.
