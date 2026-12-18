"""Read reviewed evidence in a fixed number of owner-scoped queries."""

from collections import defaultdict
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from server.src.modules.practice.model import PathCheck, StepRevision
from server.src.modules.practice.repository import PracticeTransaction

from .model import (
    AttemptEvidence, CheckedRevision, ErrorMatch, EvidenceSnapshot,
    ExerciseMetadata, PublishedHelp, RecommendationInputs, Skill, TEACHING_ASSISTANCE,
)


_OWNED = """
    with owned as (
        select id, exercise_id, original_equation, updated_at, problem_kind, assume_pos
        from practice_attempts where owner_id = %s and hidden_at is null
    )
"""


class AdaptationRepository:
    def __init__(self, database_url: str):
        self.database_url = database_url

    @contextmanager
    def read_snapshot(self):
        with psycopg.connect(self.database_url, connect_timeout=5, row_factory=dict_row) as db:
            with db.cursor() as cursor:
                cursor.execute("set transaction isolation level repeatable read read only")
                yield cursor

    def load_evidence(self, owner_id: int) -> EvidenceSnapshot:
        with self.read_snapshot() as cursor:
            return load_evidence(cursor, owner_id)

    @contextmanager
    def recommendation_snapshot(self, owner_id: int, *, embedding_spec: tuple[str, int] | None = None):
        with self.read_snapshot() as cursor:
            evidence = load_evidence(cursor, owner_id)
            exercises = PracticeTransaction(cursor).list_exercises(owner_id)
            ids = [exercise.id for exercise in exercises]
            if embedding_spec is not None:
                metadata, stored_hashes = _load_metadata_and_embedding_hashes(cursor, ids, *embedding_spec)
            else:
                metadata, stored_hashes = load_metadata(cursor, ids), None
            yield RecommendationInputs(evidence, exercises, metadata), cursor, stored_hashes

    def load_recommendation_inputs(self, owner_id: int) -> RecommendationInputs:
        with self.recommendation_snapshot(owner_id) as (inputs, _, _):
            return inputs


def _build_metadata_rows(rows):
    skills = defaultdict(list)
    difficulties = {}
    primary = {}
    for row in rows:
        exercise_id = row["id"]
        difficulties[exercise_id] = row["difficulty_rank"]
        if row["skill_key"] is not None:
            skills[exercise_id].append(Skill(row["skill_key"], row["name_vi"]))
            if row["is_primary"]:
                primary[exercise_id] = row["skill_key"]
    return {key: ExerciseMetadata(rank, tuple(skills[key]), primary.get(key)) for key, rank in difficulties.items()}


def _load_metadata_and_embedding_hashes(
    cursor, exercise_ids, model_id: str, dimensions: int,
) -> tuple[dict[int, ExerciseMetadata], dict[int, str]]:
    if not exercise_ids:
        return {}, {}
    cursor.execute(
        """
        select e.id, e.difficulty_rank, s.skill_key, s.name_vi, tag.is_primary,
               case when e.reviewed_at is not null and e.retired_at is null and e.visibility = 'public'
                    then ee.content_hash end as embedding_hash
        from exercises e
        left join exercise_skills tag on tag.exercise_id = e.id
        left join skills s on s.id = tag.skill_id and s.retired_at is null
        left join exercise_embeddings ee
          on ee.exercise_id = e.id and ee.model_id = %s and ee.dimensions = %s
        where e.id = any(%s)
        order by e.id, s.skill_key
        """,
        (model_id, dimensions, exercise_ids),
    )
    rows = cursor.fetchall()
    stored_hashes = {
        row["id"]: row["embedding_hash"]
        for row in rows if row["embedding_hash"] is not None
    }
    return _build_metadata_rows(rows), stored_hashes


def load_metadata(cursor, exercise_ids):
    if not exercise_ids:
        return {}
    cursor.execute(
        """
        select e.id, e.difficulty_rank, s.skill_key, s.name_vi, tag.is_primary
        from exercises e
        left join exercise_skills tag on tag.exercise_id = e.id
        left join skills s on s.id = tag.skill_id and s.retired_at is null
        where e.id = any(%s)
        order by e.id, s.skill_key
        """,
        (exercise_ids,),
    )
    return _build_metadata_rows(cursor.fetchall())


def load_evidence(cursor, owner_id: int) -> EvidenceSnapshot:
    """The caller supplies a transaction with a consistent snapshot."""
    cursor.execute("select transaction_timestamp() as snapshot_at")
    snapshot_at = cursor.fetchone()["snapshot_at"]
    cursor.execute(_OWNED + "select * from owned order by updated_at desc, id desc", (owner_id,))
    attempts = cursor.fetchall()
    if not attempts:
        return EvidenceSnapshot(snapshot_at, ())
    metadata = load_metadata(cursor, sorted({row["exercise_id"] for row in attempts}))
    steps = defaultdict(list)
    cursor.execute(
        _OWNED + """
        select step.* from owned join practice_steps step on step.attempt_id = owned.id
        order by step.attempt_id, step.position, step.revision_number
        """, (owner_id,),
    )
    for row in cursor.fetchall():
        steps[row["attempt_id"]].append(StepRevision(
            row["id"], row["position"], row["revision_number"], row["equation_text"], row["removed"],
        ))
    checks = defaultdict(list)
    cursor.execute(
        _OWNED + """
        select c.*, s.skill_key, p.pattern_key, p.revision_number, p.label_vi, p.explanation_vi
        from owned join practice_checks c on c.attempt_id = owned.id
        left join error_observations obs on obs.check_id = c.id
        left join error_patterns p on p.id = obs.error_pattern_id
        left join skills s on s.id = p.skill_id
        order by c.attempt_id, c.id
        """, (owner_id,),
    )
    for row in cursor.fetchall():
        check = PathCheck(
            row["id"], row["step_id"], row["predecessor_step_id"], row["outcome"],
            row["feedback"], row["is_terminal"],
        )
        match = ErrorMatch(
            row["skill_key"], row["pattern_key"], row["revision_number"],
            row["label_vi"], row["explanation_vi"],
        ) if row["pattern_key"] is not None else None
        checks[row["attempt_id"]].append(CheckedRevision(
            check, row["checked_at"], row["recorded_state_version"], match,
        ))
    help_by_attempt = defaultdict(list)
    cursor.execute(
        _OWNED + """
        select t.id, t.attempt_id, t.published_assistance, t.published_at,
               t.attempt_state_version, t.selected_step_id, t.check_id
        from owned join tutoring_exchanges t on t.attempt_id = owned.id
        where t.status = 'published' and t.published_assistance = any(%s)
        order by t.attempt_id, t.attempt_state_version, t.id
        """, (owner_id, list(TEACHING_ASSISTANCE)),
    )
    for row in cursor.fetchall():
        help_by_attempt[row["attempt_id"]].append(PublishedHelp(
            row["id"], row["published_assistance"], row["published_at"],
            row["attempt_state_version"], row["selected_step_id"], row["check_id"],
        ))
    return EvidenceSnapshot(snapshot_at, tuple(
        AttemptEvidence(
            row["id"], row["exercise_id"], row["original_equation"], row["updated_at"],
            metadata[row["exercise_id"]], tuple(steps[row["id"]]),
            tuple(checks[row["id"]]), tuple(help_by_attempt[row["id"]]),
            row["problem_kind"], row["assume_pos"],
        )
        for row in attempts
    ))
