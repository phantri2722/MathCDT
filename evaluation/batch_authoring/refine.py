"""Offline rubric for interpreting and generating edits to draft batches."""

from collections import Counter, defaultdict
from contextlib import contextmanager
import json
from pathlib import Path
from threading import Lock
from unittest.mock import patch

from server.src.modules.accounts import SessionEvidence, VerifiedAccount
from server.src.modules.adaptation.digest import build_learner_digest
from server.src.modules.adaptation.model import EvidenceSnapshot
from server.src.modules.mathematics import StackSolve
from server.src.modules.practice import PracticeService, PracticeValidationError
from server.src.modules.practice.authoring_ai import GeneratedExerciseCandidate
from server.src.modules.practice.batch_authoring import BatchAuthoringService
from server.src.modules.practice.batch_model import GenerateBatchRequest
from server.src.modules.practice.batch_refine_model import RefineBatchRequest
from tests.learner_digest_support import AS_OF

CASES_PATH = Path(__file__).with_name("refine_cases.json")


class FixtureLearners:
    @contextmanager
    def read_snapshot(self, session, ids):
        histories = {sid: EvidenceSnapshot(AS_OF, ()) for sid in ids}
        yield None, VerifiedAccount(999, "teacher"), {
            sid: build_learner_digest(history) for sid, history in histories.items()
        }, histories


class FixtureProvider:
    def __init__(self, operations):
        self.operations = operations
        self.payload = ""
        self.calls_by_alias = Counter()
        self.lock = Lock()
        self.checks = []

    def interpret_batch_refine(self, prompt):
        self.payload = prompt
        return {"operations": self.operations}

    def generate_exercise(self, prompt, skills, *, feedback=None):
        alias = int(prompt.split("Mã ẩn danh: HS-")[1].split(".")[0])
        with self.lock:
            index = self.calls_by_alias[alias]
            self.calls_by_alias[alias] += 1
        rank = int(prompt.split("Mức đích: ")[1][0])
        a, b = 17 + 70 * alias + 5 * index, 23 + 100 * alias + 9 * index
        equation = {1: f"x+{a}={b}", 2: f"2*(x+{a})={b}", 3: f"2*(x+{a})=3*(x-{b})"}[rank]
        return GeneratedExerciseCandidate(equation_text=equation, problem_kind="equation", difficulty_rank=5)

    def stack(self, text, **kwargs):
        self.checks.append(text)
        return StackSolve("ok", solution="fixture")


def _evaluate(case, catalog):
    provider = FixtureProvider(case["operations"])
    service = BatchAuthoringService(PracticeService(None, authoring_provider=provider), FixtureLearners(), None)
    request = RefineBatchRequest(
        instruction=case["instruction"], draft_revision="fixture", scope=case["scope"],
        history=case.get("history", []), draft=[
            {
                "student_id": str(row["student"]), "row_id": f'{row["student"]}:1',
                "slot": 1, "segment": row["segment"], "problem_kind": "equation",
                "skill_key": row.get("skill", "linear-equation-balance"), "target_difficulty": row["rank"],
            } for row in case["draft"]
        ],
    )
    session = SessionEvidence("fixture", "csrf", "POST")
    def identities(cursor, actor_id, aliases):
        return {"an.nguyen@school.example": aliases[24]} if 24 in aliases else {}
    failure, generated, removed, ready, generation_errors = None, [], [], [], []
    with (
        patch("server.src.modules.practice.batch_refine.load_batch_catalog", return_value=catalog),
        patch("server.src.modules.practice.batch_refine.load_identities", side_effect=identities),
        patch("server.src.modules.practice.batch_authoring.load_batch_catalog", return_value=catalog),
        patch("server.src.modules.practice.batch_authoring.load_assignment_comparisons", return_value=defaultdict(list)),
        patch("server.src.modules.practice.batch_authoring.load_identities", side_effect=identities),
        patch("server.src.modules.practice.service.solve_stack_equation", side_effect=provider.stack),
    ):
        try:
            result = service.refine(session, request, alias_key=bytes(32))
        except PracticeValidationError as error:
            failure = str(error)
        else:
            assert result.draft_revision == request.draft_revision
            specs = [edit.spec for edit in result.operations if edit.op in ("regenerate", "add")]
            generated = sorted([spec.row_id, spec.target_difficulty] for spec in specs)
            removed = sorted(edit.row_id for edit in result.operations if edit.op == "remove")
            if specs:
                rows = service.generate(session, GenerateBatchRequest(rows=specs)).rows
                ready = sorted([row.row_id, row.exercise.difficulty_rank] for row in rows if row.status == "ready")
                generation_errors = [row.code for row in rows if row.status == "error"]
    payload_reduced = all(text not in provider.payload for text in case.get("excluded_text", []))
    history_present = case.get("expected_history_text", "") in provider.payload
    expected_error = case.get("expect_error")
    passed = (
        bool(failure and expected_error in failure) if expected_error else
        failure is None and generated == sorted(case["generate"]) == ready and removed == sorted(case["remove"])
    )
    return {
        "id": case["id"], "passed": passed and payload_reduced and history_present, "patch_targets": generated,
        "removed": removed, "ready_ranks": ready, "interpretation_error": failure, "generation_errors": generation_errors,
        "fake_stack_checks": len(provider.checks), "outbound_reduced": payload_reduced, "history_present": history_present,
    }


def evaluate_refine(catalog):
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    samples = [_evaluate(case, catalog) for case in cases]
    return {"cases": len(samples), "passed": sum(sample["passed"] for sample in samples), "samples": samples}
