"""Optional end-to-end catalog verification using a trusted local STACK service."""

import json
import os
from uuid import uuid4

import pytest

from evaluation.adaptation.expanded_replay import LINEAR
from server.src.modules.adaptation.patterns import signatures
from server.src.modules.adaptation.repository import AdaptationRepository
from server.src.modules.adaptation.service import build_learner_profile
from server.src.modules.practice import PracticeRepository, PracticeService
from server.src.modules.recommendations.service import RecommendationService
from server.src.modules.tutoring.model import TutoringRequest
from server.src.modules.tutoring.repository import TutoringRepository
from server.src.modules.tutoring.service import TutoringService
from server.src.modules.tutoring.tests.fakes import FakeTutor, candidate_response
from tests.integration.test_adaptation_evidence import ROOT, adaptation_db, create_owner, import_catalog


pytestmark = pytest.mark.skipif(
    os.environ.get("MATHCDT_LIVE_STACK_TESTS") != "1",
    reason="Set MATHCDT_LIVE_STACK_TESTS=1 with a trusted STACK endpoint",
)


def test_all_skills_recognize_errors_and_follow_up_after_published_help(adaptation_db):
    db, url = adaptation_db
    import_catalog(url)
    references = json.loads(
        (ROOT / "evaluation/adaptation/skill_coverage_cases.json").read_text(encoding="utf-8")
    )
    registry = {(case.skill_key, case.pattern_key): case for case in (*signatures(), LINEAR)}
    practice = PracticeService(PracticeRepository(url))
    recommendation = RecommendationService(practice, AdaptationRepository(url), mode="profile")
    tutor = TutoringService(TutoringRepository(url), FakeTutor([candidate_response() for _ in references]),
                            adaptation_enabled=True)
    failures = []
    for key, reference in references.items():
        case = registry[(key, reference["pattern_key"])]
        exercise_id = db.execute(
            """
            select e.id from exercises e
            join exercise_skills tag on tag.exercise_id=e.id and tag.is_primary
            join skills s on s.id=tag.skill_id
            where s.skill_key=%s and e.equation_text=%s and e.problem_kind=%s and e.assume_pos=%s
            order by e.id limit 1
            """, (key, case.original, case.kind, case.assume_pos),
        ).fetchone()[0]
        owner = create_owner(db)
        attempt = practice.create_attempt(owner, exercise_id, uuid4())
        try:
            wrong = practice.submit_step(owner, attempt.id, 1, case.invalid_answer, uuid4(), 0)
            assert wrong.current_path.checks[0].outcome == "invalid"
            diagnosed = recommendation.recommend(owner)
            assert diagnosed.reason_code == "recognized_error"
            assert diagnosed.exercise.id != exercise_id and diagnosed.exercise.problem_kind == case.kind
            result = tutor.ask(
                owner, attempt.id, TutoringRequest(
                    wrong.current_path.steps[0].id, "Cho mình một gợi ý?", "hint", 1, uuid4(),
                ),
                reauthorize=lambda: True,
            )
            assert result.has_published_tutoring
            final = practice.submit_step(owner, attempt.id, 1, case.valid_answer, uuid4(), 1)
            assert final.completed
            helped = recommendation.recommend(owner)
            assert helped.reason_code == "follow_up_after_help"
            assert helped.exercise.problem_kind == case.kind and helped.exercise.id != exercise_id
            profile = build_learner_profile(AdaptationRepository(url).load_evidence(owner))
            assert profile.support[(key, "hint")].follow_ups.rate == 1
            assert key not in profile.mastery
        except (AssertionError, AttributeError, KeyError) as error:
            failures.append(f"{key}: {error}")
    assert not failures, "\n".join(failures)
