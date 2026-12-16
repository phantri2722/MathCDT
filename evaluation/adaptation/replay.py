"""Compare the three recommendation modes on synthetic, held-out evidence."""

from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from time import perf_counter

from evaluation.adaptation.expanded_replay import B0EmbeddingStore, run_phase_a_skill_replays, run_skill_replays

from server.src.modules.adaptation.model import (
    AttemptEvidence, CheckedRevision, ErrorMatch, EvidenceSnapshot, ExerciseMetadata,
    PublishedHelp, RecommendationInputs, Skill,
)
from server.src.modules.adaptation.patterns import ERROR_KEY, SKILL_KEY
from server.src.modules.practice.model import Exercise, PathCheck, StepRevision
from server.src.modules.recommendations.service import RecommendationService


MODES = ("baseline", "targeted", "profile", "profile_continue", "embedding")
START = datetime(2026, 12, 13, tzinfo=timezone.utc)
REVIEWED = ExerciseMetadata(2, (Skill(SKILL_KEY, "Cân bằng phương trình"),))


def evidence_item(index, event):
    time = START + timedelta(seconds=index)
    status = "invalid" if event in ("error", "untagged") else "valid"
    final = status == "valid"
    # This family member is distinct from the development exercise fixtures.
    step = StepRevision(index, 1, 1, "7*x=23" if not final else "x=3")
    match = ErrorMatch(SKILL_KEY, ERROR_KEY, 1, "Sai dấu", "Trừ cùng hạng tử ở hai vế.") if event == "error" else None
    check = CheckedRevision(PathCheck(index, index, None, status, is_terminal=final), time, 1, match)
    help_items = (PublishedHelp(index, "hint", time, 1, None, None),) if event == "helped" else ()
    return AttemptEvidence(
        index, 10, "7*x+1=22", time, ExerciseMetadata() if event == "untagged" else REVIEWED,
        (step,), (check,), help_items,
    )


class Replay:
    def __init__(self, trace):
        self.trace = trace
        history = tuple(reversed(tuple(
            evidence_item(index, event) for index, event in enumerate(trace["history"], start=1)
        )))
        bank = [Exercise(12, "linear-distribute", "3*(x+4)=21", False, False)]
        if not trace.get("without_comparable"):
            bank.append(Exercise(13, "comparable", "8*x-3=13", False, False))
        self.inputs = RecommendationInputs(
            EvidenceSnapshot(START, history), tuple(bank), {13: REVIEWED},
        )

    def list_exercises(self, _owner_id):
        return self.inputs.exercises

    def load_recommendation_inputs(self, _owner_id):
        return self.inputs


def main():
    traces = json.loads(Path(__file__).with_name("traces.json").read_text(encoding="utf-8"))
    store = B0EmbeddingStore()
    rule_counts = {mode: Counter() for mode in MODES}
    failures = []
    timings = {}
    for trace in traces:
        fixture = Replay(trace)
        for mode in MODES:
            result = RecommendationService(
                fixture, fixture, mode=mode, embeddings=store if mode == "embedding" else None,
            ).recommend(1)
            rule_counts[mode][result.reason_code] += 1
            selected = result.exercise
            expected = trace["expected"].get(mode, trace["expected"]["profile"])
            if selected is None or selected.exercise_key != expected or selected not in fixture.inputs.exercises or selected.has_attempt:
                failures.append(f"{trace['case']}/{mode}: expected eligible {expected}, got {selected}")
                continue
            fallback_reason = trace.get("profile_reason", trace.get("reason")) if mode in ("profile_continue", "embedding") else None
            expected_reason = trace.get(
                f"{mode}_reason",
                fallback_reason if mode in ("profile_continue", "embedding") else (trace.get("reason") if mode != "baseline" else None),
            )
            if expected_reason and (
                result.reason_code != expected_reason or trace["reason_contains"] not in result.explanation
            ):
                failures.append(f"{trace['case']}/{mode}: incorrect explanation or reason")
            if expected_reason and fixture.inputs.metadata[selected.id] != REVIEWED:
                failures.append(f"{trace['case']}/{mode}: selected the wrong skill or difficulty")
    profile_continue_timings = {}
    embedding_timings = {}
    for size in (10, 1000):
        fixture = Replay({"history": ["complete"] * size})
        policy = RecommendationService(fixture, fixture, mode="profile")
        started = perf_counter()
        for _ in range(20):
            policy.recommend(1)
        timings[size] = round((perf_counter() - started) * 50, 3)

        continue_policy = RecommendationService(fixture, fixture, mode="profile_continue")
        started = perf_counter()
        for _ in range(20):
            continue_policy.recommend(1)
        profile_continue_timings[size] = round((perf_counter() - started) * 50, 3)

        embedding_policy = RecommendationService(fixture, fixture, mode="embedding", embeddings=store)
        started = perf_counter()
        for _ in range(20):
            embedding_policy.recommend(1)
        embedding_timings[size] = round((perf_counter() - started) * 50, 3)
    expanded_counts, expanded_failures = run_skill_replays()
    failures.extend(expanded_failures)
    phase_a_counts, phase_a_failures = run_phase_a_skill_replays()
    failures.extend(phase_a_failures)
    print(json.dumps({
        "traces": len(traces), "decisions": len(traces) * len(MODES),
        "reason_counts": rule_counts, "mean_policy_ms_by_attempt_count": timings,
        "profile_continue_mean_policy_ms_by_attempt_count": profile_continue_timings,
        "embedding_mean_policy_ms_by_attempt_count": embedding_timings,
        "expanded_skill_decisions": sum(sum(values.values()) for values in expanded_counts.values()),
        "expanded_skill_reason_counts": expanded_counts,
        "phase_a_skill_reason_counts": phase_a_counts,
        "support_dependent_activation": {
            "traces_json": f"{rule_counts['profile_continue']['support_dependent_skill']}/{len(traces)}",
            "phase_a_skill_replays": f"{phase_a_counts['profile_continue']['support_dependent_skill']}/{sum(phase_a_counts['profile_continue'].values())}",
        },
        "failures": failures,
    }, indent=2))
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
