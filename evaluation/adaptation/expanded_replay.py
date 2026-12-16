"""Run per-skill synthetic recommendations and support attribution."""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from server.seed_adaptation_catalog import read_catalog
from server.src.modules.adaptation.model import (
    AttemptEvidence, CheckedRevision, ErrorMatch, EvidenceSnapshot, ExerciseMetadata,
    PublishedHelp, RecommendationInputs, Skill,
)
from server.src.modules.adaptation.patterns import (
    CheckedTransition, ERROR_KEY, SKILL_KEY, Signature, diagnose_transition, signatures,
)
from server.src.modules.adaptation.service import build_learner_profile
from server.src.modules.practice.model import Exercise, PathCheck, StepRevision
from server.src.modules.recommendations.service import RecommendationService


MODES = ("baseline", "targeted", "profile", "profile_continue", "embedding")
NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)
LINEAR = Signature(SKILL_KEY, "equation", "3*x-5=7", ERROR_KEY,
                   "Sai dấu", "Trừ cùng hạng tử ở hai vế.", "3*x=2", "x=4")


class B0EmbeddingStore:
    """In-memory vector store backed by b0_embeddings.json for DB-free replay and held-out runs."""

    def __init__(self, path: Path | None = None):
        payload = json.loads((path or Path(__file__).with_name("b0_embeddings.json")).read_text(encoding="utf-8"))
        self._by_hash = {
            row["content_hash"]: tuple(row["embedding"])
            for row in payload["exercises"].values()
        }

    def load(self, expected_hashes: dict[int, str]) -> dict[int, tuple[float, ...]]:
        return {
            key: self._by_hash[c_hash]
            for key, c_hash in expected_hashes.items()
            if c_hash in self._by_hash
        }


@dataclass
class Bank:
    inputs: RecommendationInputs

    def list_exercises(self, _owner):
        return self.inputs.exercises

    def load_recommendation_inputs(self, _owner):
        return self.inputs


def sample(signature, metadata, number, *, outcome="valid", helped=False):
    at = NOW + timedelta(seconds=number)
    answers = [(signature.valid_answer, outcome)] if outcome == "valid" else [(signature.invalid_answer, outcome)]
    if helped:
        answers.insert(0, (signature.invalid_answer, "invalid"))
    steps, checks = [], []
    for revision, (answer, status) in enumerate(answers, 1):
        event_id = number * 10 + revision
        identity = diagnose_transition(CheckedTransition(
            signature.kind, signature.assume_pos, signature.original, (), answer, status,
        ), {signature.identity})
        match = ErrorMatch(*identity, signature.label_vi, signature.explanation_vi) if identity else None
        steps.append(StepRevision(event_id, 1, revision, answer))
        checks.append(CheckedRevision(PathCheck(event_id, event_id, None, status, is_terminal=status == "valid"),
                                      at, revision, match))
    publications = (PublishedHelp(number, "hint", at, 1, steps[0].id, checks[0].check.id),) if helped else ()
    return AttemptEvidence(
        number, 1, signature.original, at, metadata, tuple(steps), tuple(checks),
        publications, signature.kind, signature.assume_pos,
    )


def run_skill_replays():
    catalog = read_catalog()
    coverage = json.loads(Path(__file__).with_name("skill_coverage_cases.json").read_text(encoding="utf-8"))
    if coverage.keys() != catalog["skills"].keys():
        raise ValueError("Replay fixtures must cover every inventoried skill")
    registrations = {(row.skill_key, row.pattern_key): row for row in (*signatures(), LINEAR)}
    store = B0EmbeddingStore()
    counts = {mode: Counter() for mode in MODES}
    failures = []
    other = Skill("replay-unrelated", "Kỹ năng đối chứng")
    other_meta = ExerciseMetadata(2, (other,))
    for skill_key, entry in coverage.items():
        signature = registrations[(skill_key, entry["pattern_key"])]
        source = next(row for row in catalog["exercises"].values()
                      if row["primary_skill_key"] == skill_key and row["equation_text"] == signature.original)
        meta = ExerciseMetadata(source["difficulty_rank"], (Skill(skill_key, catalog["skills"][skill_key]),))
        peers = [(key, row) for key, row in catalog["exercises"].items()
                 if row["primary_skill_key"] == skill_key and row != source and (
                     row["problem_kind"], row["assume_pos"], row["difficulty_rank"]
                 ) == (signature.kind, signature.assume_pos, meta.difficulty)]
        if not peers:
            failures.append(f"{skill_key}: no comparable candidate")
            continue
        competitor = Exercise(10, "linear-distribute", "2*(x+3)=10", False, False)
        exercises = (competitor, *(Exercise(
            index, key, row["equation_text"], False, False, problem_kind=signature.kind,
            assume_pos=signature.assume_pos,
        ) for index, (key, row) in enumerate(peers, 11)))
        metadata = {exercise.id: meta for exercise in exercises[1:]} | {10: other_meta}
        competitor_history = tuple(sample(LINEAR, other_meta, index) for index in (-1, -2, -3))
        correct = sample(signature, meta, 3)
        wrong = sample(signature, meta, 1, outcome="invalid")
        assisted = sample(signature, meta, 3, helped=True)
        for event, history, expected in (
            ("error", (wrong,), ("not_attempted", "recognized_error", "recognized_error", "recognized_error", "recognized_error")),
            ("help", (assisted,), ("not_attempted", "follow_up_after_help", "follow_up_after_help", "follow_up_after_help", "follow_up_after_help")),
            ("mastery", (correct, sample(signature, meta, 2), wrong),
             ("not_attempted", "not_attempted", "skill_practice", "skill_practice", "skill_practice")),
            ("unsupported", (sample(signature, meta, 3, outcome="unsupported"),), ("not_attempted",) * 5),
            ("checker-failure", (sample(signature, meta, 3, outcome="check_failed"),), ("not_attempted",) * 5),
            ("hidden", (), ("not_attempted",) * 5),
        ):
            # Include a competing skill with stronger mastery in the ranking trace.
            active_attempts = history + competitor_history if event == "mastery" else history
            evidence = EvidenceSnapshot(NOW, active_attempts)
            if event == "help":
                support = build_learner_profile(evidence).support.get((skill_key, "hint"))
                if support is None or support.follow_ups.rate != 1:
                    failures.append(f"{skill_key}: support attribution failed")
            bank = Bank(RecommendationInputs(evidence, exercises, metadata))
            for mode, expected_reason in zip(MODES, expected):
                decision = RecommendationService(
                    bank, bank, mode=mode, embeddings=store if mode == "embedding" else None,
                ).recommend(1)
                counts[mode][decision.reason_code] += 1
                desired_skill = other.key if expected_reason == "not_attempted" else skill_key
                selected = metadata[decision.exercise.id].primary_skill if decision.exercise else None
                if decision.reason_code != expected_reason or not selected or selected.key != desired_skill:
                    failures.append(f"{skill_key}/{event}/{mode}: expected {expected_reason} and {desired_skill}")
    return counts, failures


def run_phase_a_skill_replays():
    """Run Phase A scenarios (short history and support-dependent skill) across all 37 skills."""
    catalog = read_catalog()
    coverage = json.loads(Path(__file__).with_name("skill_coverage_cases.json").read_text(encoding="utf-8"))
    registrations = {(row.skill_key, row.pattern_key): row for row in (*signatures(), LINEAR)}
    counts = {mode: Counter() for mode in ("profile", "profile_continue")}
    failures = []
    other = Skill("replay-unrelated", "Kỹ năng đối chứng")
    other_meta = ExerciseMetadata(2, (other,))
    for skill_key, entry in coverage.items():
        signature = registrations[(skill_key, entry["pattern_key"])]
        source = next(row for row in catalog["exercises"].values()
                      if row["primary_skill_key"] == skill_key and row["equation_text"] == signature.original)
        meta = ExerciseMetadata(source["difficulty_rank"], (Skill(skill_key, catalog["skills"][skill_key]),))
        peers = [(key, row) for key, row in catalog["exercises"].items()
                 if row["primary_skill_key"] == skill_key and row != source and (
                     row["problem_kind"], row["assume_pos"], row["difficulty_rank"]
                 ) == (signature.kind, signature.assume_pos, meta.difficulty)]
        if not peers:
            failures.append(f"phase_a/{skill_key}: no comparable candidate")
            continue
        competitor = Exercise(10, "linear-distribute", "2*(x+3)=10", False, False)
        exercises = (competitor, *(Exercise(
            index, key, row["equation_text"], False, False, problem_kind=signature.kind,
            assume_pos=signature.assume_pos,
        ) for index, (key, row) in enumerate(peers, 11)))
        metadata = {exercise.id: meta for exercise in exercises[1:]} | {10: other_meta}

        complete_attempt = sample(signature, meta, 1)
        helped_base = sample(signature, meta, 2, outcome="invalid")
        help_exchanges = tuple(
            PublishedHelp(i, assistance, NOW + timedelta(seconds=i), 1, helped_base.steps[0].id, helped_base.checks[0].check.id)
            for i, assistance in enumerate(("concept", "hint", "worked_step"), start=1)
        )
        support_attempt = AttemptEvidence(
            helped_base.id,
            helped_base.exercise_id,
            helped_base.original_equation,
            helped_base.updated_at,
            meta,
            helped_base.steps,
            # Use an unsupported check so Tầng 1 invalid_attempt_practice does not preempt Tầng 2a.
            (CheckedRevision(PathCheck(21, 21, None, "unsupported"), NOW, 1, None),),
            help_exchanges,
            signature.kind,
            signature.assume_pos,
        )

        for event, history, expected in (
            ("short_history_complete", (complete_attempt,), ("not_attempted", "continue_recent_skill")),
            ("support_dependent", (support_attempt,), ("not_attempted", "support_dependent_skill")),
        ):
            bank = Bank(RecommendationInputs(EvidenceSnapshot(NOW, history), exercises, metadata))
            for mode, expected_reason in zip(("profile", "profile_continue"), expected):
                decision = RecommendationService(bank, bank, mode=mode).recommend(1)
                counts[mode][decision.reason_code] += 1
                desired_skill = other.key if expected_reason == "not_attempted" else skill_key
                selected = metadata[decision.exercise.id].primary_skill if decision.exercise else None
                if decision.reason_code != expected_reason or not selected or selected.key != desired_skill:
                    failures.append(f"phase_a/{skill_key}/{event}/{mode}: expected {expected_reason} and {desired_skill}, got {decision.reason_code}")
                if expected_reason == "support_dependent_skill" and "MathCDT đã gửi 3 lượt trợ giúp" not in decision.explanation:
                    failures.append(f"phase_a/{skill_key}/{event}/{mode}: missing CON-002 explanation")
    return counts, failures
