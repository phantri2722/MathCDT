"""Read learner digests for verified staff in one database snapshot."""

from collections.abc import Iterable
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Literal

from server.src.modules.accounts import SessionEvidence, VerifiedSessionResolver
from server.src.modules.adaptation.digest import AssignmentDeadline, LearnerDigest, build_learner_digest
from server.src.modules.adaptation.repository import AdaptationRepository, load_evidence

from .service import PracticeForbidden, PracticeValidationError


@dataclass(frozen=True)
class ExcludedLearner:
    status: Literal["invalid_target", "unverified"]
    reason: str


class LearnerDigestService:
    def __init__(self, repository: AdaptationRepository, sessions: VerifiedSessionResolver):
        self.repository = repository
        self.sessions = sessions

    def read(
        self, session: SessionEvidence, student_ids: Iterable[int], *, as_of: datetime | None = None,
    ) -> dict[int, LearnerDigest | ExcludedLearner]:
        """Read current records using the transaction clock or an explicit fixture clock."""
        with self.read_snapshot(session, student_ids, as_of=as_of) as (_, _, result, _):
            return result

    @contextmanager
    def read_snapshot(
        self, session: SessionEvidence, student_ids: Iterable[int], *, as_of: datetime | None = None,
        max_verified_students: int | None = None,
    ):
        """Share the verified learner snapshot with staff practice workflows."""
        actor = self.sessions.resolve(session)
        if actor is None or actor.role not in ("teacher", "admin"):
            raise PracticeForbidden("Role not permitted")

        ids = list(dict.fromkeys(student_ids))
        if as_of is not None and as_of.utcoffset() is None:
            raise ValueError("as_of must include a time zone")
        result, histories = {}, {}
        if not ids:
            yield None, actor, result, histories
            return
        with self.repository.read_snapshot() as cursor:
            cursor.execute(
                "select id, verified_at from accounts where role = 'student' and id = any(%s)",
                (ids,),
            )
            students = {row["id"]: row for row in cursor.fetchall()}
            if max_verified_students is not None and sum(
                row["verified_at"] is not None for row in students.values()
            ) > max_verified_students:
                raise PracticeValidationError("Một bản nháp tối đa 100 ô. Hãy giảm số học sinh hoặc số bài.")
            for student_id in ids:
                student = students.get(student_id)
                if student is None:
                    result[student_id] = ExcludedLearner("invalid_target", "Học sinh không hợp lệ")
                elif student["verified_at"] is None:
                    result[student_id] = ExcludedLearner("unverified", "Chưa xác thực email")
                else:
                    evidence = load_evidence(cursor, student_id)
                    if as_of is not None:
                        evidence = replace(evidence, snapshot_at=as_of.astimezone(timezone.utc))
                    cursor.execute(
                        """
                        select ea.id as assignment_id, ea.exercise_id, e.equation_text, ea.due_at
                        from exercise_assignments ea
                        join exercises e on e.id = ea.exercise_id
                        where ea.student_id = %s and ea.revoked_at is null and e.retired_at is null
                          and ea.due_at < %s
                        """,
                        (student_id, evidence.snapshot_at),
                    )
                    deadlines = tuple(AssignmentDeadline(**row) for row in cursor.fetchall())
                    result[student_id] = build_learner_digest(evidence, deadlines)
                    histories[student_id] = evidence
            yield cursor, actor, result, histories
