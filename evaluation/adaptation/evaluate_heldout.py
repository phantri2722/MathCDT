"""Measure recommendation fit and diagnosis transfer on fresh exercise prompts."""

import argparse
from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from evaluation.adaptation.expanded_replay import B0EmbeddingStore, Bank, LINEAR, MODES
from server.seed_adaptation_catalog import database_url, read_catalog
from server.src.modules.adaptation.model import (
    AttemptEvidence, CheckedRevision, ErrorMatch, EvidenceSnapshot, ExerciseMetadata,
    PublishedHelp, RecommendationInputs,
)
from server.src.modules.adaptation.patterns import CheckedTransition, diagnose_transition, signatures
from server.src.modules.adaptation.repository import AdaptationRepository
from server.src.modules.adaptation.service import build_learner_profile, derive_attempt_facts
from server.src.modules.mathematics import check_stack_step
from server.src.modules.practice.model import Exercise, PathCheck, StepRevision
from server.src.modules.recommendations.service import Recommendation, RecommendationService


ROOT = Path(__file__).resolve().parent
NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)


def evaluate_checks(row, active, rules):
    checks = []
    for answer in (row["wrong"], row["correct"]):
        grade = check_stack_step(row["original"], (), answer, kind=row["kind"], assume_pos=row.get("assume_pos", False))
        match = diagnose_transition(
            CheckedTransition(row["kind"], row.get("assume_pos", False), row["original"], (), answer, grade.status),
            active,
        )
        evidence = None
        if match:
            rule = rules[match]
            evidence = ErrorMatch(*match, rule.label_vi, rule.explanation_vi)
        checks.append((answer, grade, evidence))
    return tuple(checks)


def attempt(row, checked, source_id, meta, number, *, helped=False):
    updated = NOW + timedelta(seconds=number)
    steps, checks = [], []
    for revision, (text, verdict, match) in enumerate(checked, 1):
        event_id = number * 10 + revision
        steps.append(StepRevision(event_id, 1, revision, text))
        checks.append(CheckedRevision(
            PathCheck(event_id, event_id, None, verdict.status, is_terminal=verdict.terminal),
            updated + timedelta(milliseconds=revision), revision, match,
        ))
    offers = (PublishedHelp(number, "hint", updated, 1, steps[0].id, checks[0].check.id),) if helped else ()
    return AttemptEvidence(
        number, source_id, row["original"], updated, meta, tuple(steps), tuple(checks), offers,
        row["kind"], row.get("assume_pos", False),
    )


def fit(exercise, metadata, row, rank):
    if exercise is None:
        return False, False
    item = metadata.get(exercise.id, ExerciseMetadata())
    primary = item.primary_skill
    same_skill = primary is not None and primary.key == row["skill"]
    comparable = (
        same_skill and exercise.problem_kind == row["kind"]
        and exercise.assume_pos == row.get("assume_pos", False) and item.difficulty == rank
    )
    return same_skill, comparable


def bank_history_cases(cases, inputs, catalog, primary_rules, all_rules):
    by_skill = {
        item.primary_skill.key: item.primary_skill
        for item in inputs.metadata.values() if item.primary_skill
    }
    outcomes = {}
    used = []
    rules = {item.identity: item for item in all_rules}
    for index, row in enumerate(cases, 1):
        key, rule = row["skill"], primary_rules[row["skill"]]
        active = {identity for identity in rules if identity[0] == key}
        wrong, correct = evaluate_checks(row, active, rules)
        outcome = outcomes[key] = {
            "kind": row["kind"],
            "wrong_status": wrong[1].status, "correct_status": correct[1].status,
            "correct_terminal": correct[1].terminal,
            "wrong_diagnosis": wrong[2].pattern_key if wrong[2] else None,
            "correct_diagnosed": correct[2] is not None,
        }
        source = next(
            item for item in catalog["exercises"].values()
            if item["primary_skill_key"] == key and item["equation_text"] == rule.original
        )
        if key not in by_skill:
            outcome["excluded"] = "Skill has no primary exercise in the evaluated bank."
        elif wrong[1].status != "invalid" or not correct[1].terminal:
            outcome["excluded"] = "STACK did not confirm the expected wrong and terminal-correct pair."
        else:
            meta = ExerciseMetadata(source["difficulty_rank"], (by_skill[key],))
            exercise_id = -(index + 1)
            if not any(fit(item, inputs.metadata, row, meta.difficulty)[1] for item in inputs.exercises):
                outcome["excluded"] = "No active same-rank comparable candidate in the evaluated bank."
            else:
                used.append((row, exercise_id, meta, wrong, correct))
    return used, outcomes


def compare(cases, bank, outcomes):
    metrics = {}
    failures = []
    by_kind = Counter()
    store = B0EmbeddingStore()
    for index, (row, source_id, meta, wrong, correct) in enumerate(cases):
        other, other_source, other_meta, _, other_correct = cases[(index + 1) % len(cases)]
        other_history = tuple(attempt(other, (other_correct,), other_source, other_meta, n) for n in (4, 3, 2, 1))
        recent_other_history = tuple(
            attempt(other, (other_correct,), other_source, other_meta, n) for n in (12, 11, 10, 9)
        )
        wrong_attempt = attempt(row, (wrong,), source_id, meta, 8)
        assisted = attempt(row, (wrong, correct), source_id, meta, 8, helped=True)
        corrected = attempt(row, (wrong, correct), source_id, meta, 8)
        mastery = tuple(attempt(row, (correct,), source_id, meta, n) for n in (8, 7, 6))
        by_kind[row["kind"]] += 1
        source = Exercise(source_id, "evaluation-source", row["original"], True, False,
                          problem_kind=row["kind"], assume_pos=row.get("assume_pos", False))
        competitor = Exercise(other_source, "evaluation-competitor", other["original"], True, False,
                              problem_kind=other["kind"], assume_pos=other.get("assume_pos", False))
        metadata = {**bank.metadata, source_id: meta, other_source: other_meta}
        observations = outcomes[row["skill"]]["recommendations"] = {}
        for event, history in (
            ("first_invalid", (wrong_attempt,)),
            ("corrected_after_published_hint", (assisted,)),
            ("three_completions_with_stronger_competing_skill", (*mastery, *other_history)),
            ("weaker_skill_is_not_latest", (*recent_other_history, *mastery)),
            ("correction_without_help", (corrected,)),
            ("comparable_exercises_exhausted", (assisted,)),
        ):
            exercises = bank.exercises
            if event == "comparable_exercises_exhausted":
                exercises = tuple(
                    replace(exercise, has_attempt=True)
                    if fit(exercise, metadata, row, meta.difficulty)[1] else exercise
                    for exercise in exercises
                )
            evidence = EvidenceSnapshot(NOW, history)
            if event == "corrected_after_published_hint":
                value = build_learner_profile(evidence).support[(row["skill"], "hint")]
                if value.follow_ups.rate != 1:
                    failures.append(f"{row['skill']}: follow-up attribution")
            reference = Bank(RecommendationInputs(evidence, (*exercises, source, competitor), metadata))
            observations[event] = {}
            for mode in (*MODES, "last_skill"):
                decision = (
                    repeat_last_skill(reference) if mode == "last_skill"
                    else RecommendationService(
                        reference, reference, mode=mode, embeddings=store if mode == "embedding" else None,
                    ).recommend(0)
                )
                same_skill, comparable = fit(decision.exercise, metadata, row, meta.difficulty)
                count = metrics.setdefault(event, {}).setdefault(mode, Counter())
                count["total"] += 1
                count["same_skill"] += same_skill
                count["comparable"] += comparable
                count[decision.reason_code] += 1
                observations[event][mode] = {
                    "exercise": decision.exercise.exercise_key if decision.exercise else None,
                    "reason": decision.reason_code, "same_skill": same_skill, "comparable": comparable,
                }
                if decision.exercise and decision.exercise.has_attempt:
                    failures.append(f"{row['skill']}/{event}/{mode}: returned attempted exercise")
                if event in ("correction_without_help", "comparable_exercises_exhausted") and decision.reason_code in (
                    "recognized_error", "follow_up_after_help",
                ):
                    failures.append(f"{row['skill']}/{event}/{mode}: stale or ineligible trigger")
    return metrics, by_kind, failures


def repeat_last_skill(bank):
    """Simple comparison policy: the most recent checked skill at the same rank."""
    inputs = bank.inputs
    for sample in inputs.evidence.attempts:
        if not derive_attempt_facts(sample).eligible or sample.metadata.primary_skill is None:
            continue
        if sample.metadata.difficulty is not None:
            for exercise in inputs.exercises:
                comparable = fit(exercise, inputs.metadata, {
                    "skill": sample.metadata.primary_skill.key, "kind": sample.problem_kind,
                    "assume_pos": sample.assume_pos,
                }, sample.metadata.difficulty)[1]
                if not exercise.has_attempt and comparable:
                    return Recommendation(exercise, "repeat_last_skill", "")
        break
    return RecommendationService(bank).recommend(0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-env", default="DATABASE_URL")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    catalog = read_catalog()
    rows = json.loads((ROOT / "heldout_cases.json").read_text(encoding="utf-8"))
    controls = json.loads((ROOT / "skill_coverage_cases.json").read_text(encoding="utf-8"))
    all_rules = (*signatures(), LINEAR)
    registered = {(rule.skill_key, rule.pattern_key): rule for rule in all_rules}
    primary_rules = {key: registered[(key, value["pattern_key"])] for key, value in controls.items()}
    if {row["skill"] for row in rows} != set(catalog["skills"]) or len(rows) != len(catalog["skills"]):
        parser.error("The held-out sample must contain one case per catalog skill.")
    seen = {"".join(item["equation_text"].split()) for item in catalog["exercises"].values()}
    seen.update("".join(rule.original.split()) for rule in all_rules)
    if any("".join(row["original"].split()) in seen for row in rows):
        parser.error("A held-out exercise overlaps the catalog or diagnostic registry.")
    db = AdaptationRepository(database_url(args.database_env))
    bank = db.load_recommendation_inputs(0)
    cases, outcomes = bank_history_cases(rows, bank, catalog, primary_rules, all_rules)
    metrics, by_kind, failures = compare(cases, bank, outcomes)

    counts = Counter()
    for key, rule in primary_rules.items():
        row = {"kind": rule.kind, "original": rule.original, "assume_pos": rule.assume_pos,
               "wrong": rule.invalid_answer, "correct": rule.valid_answer}
        wrong, correct = evaluate_checks(row, {rule.identity}, {rule.identity: rule})
        counts["total"] += 1
        counts["wrong_confirmation"] += wrong[1].status == "invalid"
        counts["recognized"] += wrong[2] is not None
        counts["correct_diagnosed"] += correct[2] is not None

    report = {
        "active_bank_exercises": len(bank.exercises),
        "heldout_exercises": len(rows),
        "paired_scenarios_per_mode": len(cases) * len(metrics),
        "included_by_kind": by_kind,
        "heldout_diagnosis": {
            "confirmed_invalid": sum(row["wrong_status"] == "invalid" for row in outcomes.values()),
            "recognized": sum(bool(row["wrong_diagnosis"]) for row in outcomes.values()),
            "correct_diagnosed": sum(row["correct_diagnosed"] for row in outcomes.values()),
            "verified_terminal": sum(row["correct_terminal"] for row in outcomes.values()),
        },
        "registered_controls": counts,
        "recommendations": metrics,
        "failures": failures,
        "per_skill": outcomes,
    }
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "per_skill"}, indent=2))
    return bool(failures or not cases)


if __name__ == "__main__":
    raise SystemExit(main())
