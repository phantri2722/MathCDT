"""Fixed-clock evidence built from the same data as the demo seeder."""

from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timedelta, timezone

from server.demo_data import ASSIGNMENTS, ATTEMPTS, STUDENT_PROFILES, TEACHER_EXERCISES
from server.seed_adaptation_catalog import read_catalog
from server.src.modules.adaptation.digest import AssignmentDeadline
from server.src.modules.adaptation.model import (
    AttemptEvidence, CheckedRevision, ErrorMatch, EvidenceSnapshot, ExerciseMetadata, PublishedHelp, Skill,
)
from server.src.modules.adaptation.patterns import (
    ERROR_KEY, SKILL_KEY, CheckedTransition, diagnose_transition, signatures,
)
from server.src.modules.practice.model import PathCheck, StepRevision


AS_OF = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
CATALOG = read_catalog()
EXERCISES = {
    **CATALOG["exercises"],
    **{exercise.exercise_key: {
        **asdict(exercise), "secondary_skill_keys": [], "assume_pos": False,
    } for exercise in TEACHER_EXERCISES},
}
EXERCISE_IDS = {key: index for index, key in enumerate(EXERCISES, start=1)}
PATTERNS = {
    signature.identity: ErrorMatch(
        signature.skill_key, signature.pattern_key, signature.revision, signature.label_vi, signature.explanation_vi,
    ) for signature in signatures()
}
PATTERNS[SKILL_KEY, ERROR_KEY, 1] = ErrorMatch(
    SKILL_KEY, ERROR_KEY, 1, "Sai dấu khi chuyển hạng tử",
    "Để khử hạng tử hằng ở một vế, hãy trừ cùng hạng tử đó ở cả hai vế.",
)
VALID_UNFINISHED = {
    ("demo-teacher-public-1", "4*x - 7 = 9"),
    ("linear-both-sides", "3*x+2=11"),
}
EXPECTED_SEGMENTS = {
    "A": "weak", "B": "support_dependent", "C": "developing", "D": "developing",
    "E": "advanced", "G": "unverified",
}


def expected_segment(email):
    profile = STUDENT_PROFILES[email]
    if profile.group_code == "F":
        return "cold_start" if profile.group_name.startswith("Cold-start") else "lapsed"
    return EXPECTED_SEGMENTS[profile.group_code]


def _attempt_evidence(spec, attempt_id, exercise_id):
    exercise = EXERCISES[spec.exercise_key]
    primary = exercise["primary_skill_key"]
    skills = tuple(Skill(key, CATALOG["skills"][key]) for key in sorted([primary, *exercise["secondary_skill_keys"]]))
    patterns = {key for key in PATTERNS if any(skill.key == key[0] for skill in skills)}
    base = AS_OF - timedelta(days=spec.days_ago)
    steps, checks, help_rows = [], [], []
    current = {}
    for index, (position, text) in enumerate(spec.steps, start=1):
        step_id = attempt_id * 100 + index
        revision = current[position].revision_number + 1 if position in current else 1
        step = StepRevision(step_id, position, revision, text, False)
        current[position] = step
        prior = tuple(current[i].equation_text for i in range(1, position))
        terminal = spec.expected_completed and index == len(spec.steps)
        superseded = any(later_position == position for later_position, _ in spec.steps[index:])
        invalid = superseded or (
            index == len(spec.steps) and not terminal and (spec.exercise_key, text) not in VALID_UNFINISHED
        )
        outcome = "invalid" if invalid else "valid"
        predecessor = current[position - 1].id if position > 1 else None
        at = base + timedelta(seconds=90 * index + 2)
        check = PathCheck(step_id, step_id, predecessor, outcome, "Fixture", terminal)
        match = diagnose_transition(CheckedTransition(
            exercise["problem_kind"], exercise["assume_pos"], exercise["equation_text"], prior, text, outcome,
        ), patterns)
        steps.append(step)
        checks.append(CheckedRevision(check, at, index, PATTERNS.get(match)))
        for exchange in spec.tutor_exchanges:
            if exchange.after_step_idx == index:
                published_at = at + timedelta(seconds=17 + 20 * len(help_rows))
                help_rows.append(PublishedHelp(
                    attempt_id * 100 + len(help_rows) + 1, exchange.help_level, published_at, index, step_id, check.id,
                ))
    updated = max([row.checked_at for row in checks] + [row.published_at for row in help_rows], default=base)
    return AttemptEvidence(
        attempt_id, exercise_id, exercise["equation_text"], updated,
        ExerciseMetadata(exercise["difficulty_rank"], skills, primary),
        tuple(steps), tuple(checks), tuple(help_rows), exercise["problem_kind"], exercise["assume_pos"],
    )


def demo_history(exercise_ids=EXERCISE_IDS):
    attempts, deadlines = defaultdict(list), defaultdict(list)
    for index, spec in enumerate(ATTEMPTS, start=1000):
        attempts[spec.student_email].append(_attempt_evidence(spec, index, exercise_ids[spec.exercise_key]))
    for index, spec in enumerate(ASSIGNMENTS, start=1000):
        deadlines[spec.student_email].append(AssignmentDeadline(
            index, exercise_ids[spec.exercise_key], EXERCISES[spec.exercise_key]["equation_text"],
            AS_OF + timedelta(hours=spec.due_hours),
        ))
    return attempts, deadlines


def demo_snapshot(email, history):
    attempts, deadlines = history
    return EvidenceSnapshot(AS_OF, tuple(attempts[email])), tuple(deadlines[email])
