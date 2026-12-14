"""Derive current attempt facts and learner summaries from committed evidence."""

from collections import defaultdict

from server.src.modules.practice.path import evaluate_path

from .model import (
    AttemptEvidence, AttemptFacts, ErrorSummary, EvidenceSnapshot, LearnerProfile,
    MasterySummary, Observation, OutcomeSummary, PerformanceSummary, Samples,
    StrategySummary, SupportSummary,
)
from .patterns import match_strategies


PERFORMANCE_WINDOW = 10


def derive_attempt_facts(attempt: AttemptEvidence) -> AttemptFacts:
    by_id = {item.check.id: item for item in attempt.checks}
    path = evaluate_path(attempt.steps, (item.check for item in attempt.checks))
    prefix = []
    blocking = None
    for position, (step, check) in enumerate(zip(path.steps, path.checks), start=1):
        if step.position != position or check is None:
            break
        if check.outcome != "valid":
            blocking = by_id[check.id]
            break
        prefix.append((step, check))
    error = blocking.error if blocking and blocking.check.outcome == "invalid" else None
    if error and not any(skill.key == error.skill_key for skill in attempt.metadata.skills):
        error = None
    return AttemptFacts(
        attempt, path.completed,
        any(check is not None and check.outcome in ("valid", "invalid") for check in path.checks),
        tuple(prefix), blocking, error,
    )


def _outcomes(records):
    return OutcomeSummary(
        Samples(tuple(observation for observation, _ in records)),
        Samples(tuple(observation for observation, success in records if success)),
    )


def build_learner_profile(evidence: EvidenceSnapshot) -> LearnerProfile:
    positive, negative = defaultdict(list), defaultdict(list)
    errors, strategies = defaultdict(list), defaultdict(list)
    performance = defaultdict(list)
    ordered = sorted(evidence.attempts, key=lambda attempt: (attempt.updated_at, attempt.id), reverse=True)
    for attempt in ordered:
        facts = derive_attempt_facts(attempt)
        checks = {item.check.id: item for item in attempt.checks}
        tags = attempt.metadata.skills
        error_observation = None
        if facts.error:
            error_observation = Observation(
                attempt.id, facts.blocking.checked_at, facts.blocking.check.id,
                pattern_revision=facts.error.revision,
            )
            errors[(facts.error.skill_key, facts.error.pattern_key)].append(error_observation)
        last = facts.valid_prefix[-1][1] if facts.completed else None
        if facts.eligible:
            for skill in tags:
                if len(performance[skill.key]) < PERFORMANCE_WINDOW:
                    performance[skill.key].append((
                        Observation(attempt.id, attempt.updated_at, last.id if last else None),
                        facts.completed, bool(attempt.help),
                    ))
        if len(tags) != 1:
            continue
        skill_key = tags[0].key
        if not attempt.help:
            if last:
                positive[skill_key].append(Observation(attempt.id, checks[last.id].checked_at, last.id))
            elif error_observation:
                negative[skill_key].append(error_observation)
        for tagged_skill, strategy, check_id in match_strategies(attempt.original_equation, facts.valid_prefix):
            if tagged_skill == skill_key:
                strategies[(skill_key, strategy)].append(
                    Observation(attempt.id, checks[check_id].checked_at, check_id)
                )
    return LearnerProfile(
        evidence.snapshot_at,
        {key: MasterySummary(Samples(tuple(positive[key])), Samples(tuple(negative[key])))
         for key in sorted(positive.keys() | negative.keys())},
        {key: ErrorSummary(tuple(rows)) for key, rows in errors.items()},
        {key: StrategySummary(tuple(rows)) for key, rows in strategies.items()},
        {key: PerformanceSummary(
            _outcomes([(row, success) for row, success, helped in rows if not helped]),
            _outcomes([(row, success) for row, success, helped in rows if helped]),
        ) for key, rows in performance.items()},
        build_support_summaries(ordered),
    )


def _first_follow_up(attempt, exchange, steps, checks):
    selected = steps.get(exchange.selected_step_id)
    binding = checks.get(exchange.selected_check_id)
    if selected is None or binding is None or binding.check.step_id != selected.id:
        return None
    subsequent = []
    for entry in attempt.checks:
        step = steps.get(entry.check.step_id)
        if (step is None or step.removed or step.position != selected.position
                or step.revision_number <= selected.revision_number):
            continue
        if entry.state_version is None or entry.state_version > exchange.state_version:
            subsequent.append(entry)
    known = [entry for entry in subsequent if entry.state_version is not None]
    first = min(known, key=lambda entry: (entry.state_version, entry.check.id), default=None)
    if first is None or any(entry.state_version is None and entry.check.id < first.check.id for entry in subsequent):
        return None
    return first, binding.check.predecessor_step_id


def build_support_summaries(attempts) -> dict[tuple[str, str], SupportSummary]:
    offered, follow_ups = defaultdict(list), defaultdict(list)
    for attempt in attempts:
        if len(attempt.metadata.skills) != 1 or not attempt.help:
            continue
        skill = attempt.metadata.skills[0].key
        steps = {step.id: step for step in attempt.steps}
        checks = {entry.check.id: entry for entry in attempt.checks}
        attribution = {}
        for exchange in sorted(attempt.help, key=lambda item: (item.state_version, item.id)):
            key = skill, exchange.assistance
            offered[key].append(Observation(
                attempt.id, exchange.published_at, exchange.selected_check_id, exchange.id,
            ))
            episode = _first_follow_up(attempt, exchange, steps, checks)
            if episode:
                first, predecessor = episode
                attribution[first.check.id] = (exchange, first, predecessor)
        for exchange, first, predecessor in attribution.values():
            if first.check.predecessor_step_id == predecessor and first.check.outcome in ("valid", "invalid"):
                observation = Observation(attempt.id, first.checked_at, first.check.id, exchange.id)
                follow_ups[(skill, exchange.assistance)].append((observation, first.check.outcome == "valid"))
    return {
        key: SupportSummary(Samples(tuple(rows)), _outcomes(follow_ups[key]))
        for key, rows in offered.items()
    }
