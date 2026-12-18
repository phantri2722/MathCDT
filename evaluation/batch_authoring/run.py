"""Run the offline batch-authoring rubric and audit demo anchor coverage."""

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import replace
import json
from pathlib import Path
import re
from threading import Lock
from time import monotonic
from unittest.mock import patch

from evaluation.batch_authoring.refine import evaluate_refine
from server.demo_data import STUDENT_PROFILES, UNVERIFIED_STUDENTS
from server.src.modules.accounts import SessionEvidence, VerifiedAccount
from server.src.modules.adaptation.digest import build_learner_digest
from server.src.modules.adaptation.model import EvidenceSnapshot
from server.src.modules.mathematics import StackSolve
from server.src.modules.practice import PracticeService
from server.src.modules.practice.authoring_ai import GeneratedExerciseCandidate
from server.src.modules.practice.batch_authoring import BatchAuthoringService
from server.src.modules.practice.batch_catalog import BatchCatalog
from server.src.modules.practice.batch_model import GenerateBatchRequest, PlanBatchRequest
from server.src.modules.practice.batch_planner import plan_batch
from server.src.modules.practice.batch_structure import structure
from server.src.modules.practice.learner_digest import ExcludedLearner
from server.src.modules.practice.model import Exercise, SkillSummary
from tests.learner_digest_support import AS_OF, CATALOG, EXERCISES, EXERCISE_IDS, demo_history, demo_snapshot


CASES_PATH = Path(__file__).with_name("cases.json")


def fixture_catalog():
    return BatchCatalog(
        tuple(SkillSummary(i, key, name) for i, (key, name) in enumerate(CATALOG["skills"].items(), 1)),
        tuple(Exercise(
            EXERCISE_IDS[key], key, row["equation_text"], False, False, problem_kind=row["problem_kind"],
            assume_pos=row["assume_pos"], difficulty_rank=row["difficulty_rank"],
            primary_skill_key=row["primary_skill_key"], visibility=row.get("visibility", "public"),
        ) for key, row in EXERCISES.items()),
    )


def demo_coverage(catalog):
    histories, digests, groups = {}, {}, defaultdict(list)
    history = demo_history()
    for student, (email, profile) in enumerate(STUDENT_PROFILES.items(), 1):
        if email in UNVERIFIED_STUDENTS:
            digests[student] = ExcludedLearner("unverified", "Chưa xác thực email")
        else:
            histories[student], deadlines = demo_snapshot(email, history)
            digests[student] = build_learner_digest(histories[student], deadlines)
            groups[profile.group_code].append(student)
    scenarios = [
        ("all", list(digests), 1, None),
        ("A_level_1", groups["A"], 1, 1),
        ("E_three_level_3", groups["E"], 3, 3),
        ("cold_start", [sid for sid in histories if digests[sid].segment == "cold_start"], 3, None),
    ]
    report = {}
    for name, selected, count, rank in scenarios:
        plan = plan_batch(
            PlanBatchRequest(student_ids=list(map(str, selected)), count_per_student=count, target_difficulty=rank),
            {student: digests[student] for student in selected}, histories, catalog,
        )
        missing = Counter(
            (spec.skill_key, spec.problem_kind, spec.target_difficulty)
            for item in plan.specs for row in item.rows
            if not row.has_difficulty_anchor for spec in (row.spec,)
        )
        report[name] = {
            "selected": len(selected),
            "excluded": len(plan.excluded),
            "segments": dict(Counter(item.segment for item in plan.specs)),
            "rows": sum(len(item.rows) for item in plan.specs),
            "missing": [
                {"skill": key, "kind": kind, "rank": rank, "rows": n}
                for (key, kind, rank), n in sorted(missing.items())
            ],
        }
    return report


class FixtureCursor:
    def execute(self, query, params):
        pass

    def fetchall(self):
        return []


class FixtureLearners:
    def __init__(self, history):
        self.history = history

    @contextmanager
    def read_snapshot(self, session, student_ids):
        histories = {student: self.history if student == 1 else EvidenceSnapshot(AS_OF, ()) for student in student_ids}
        yield FixtureCursor(), VerifiedAccount(3, "teacher"), {
            student: build_learner_digest(history) for student, history in histories.items()
        }, histories


class FixtureProvider:
    def __init__(self, script, kind):
        self.script = script
        self.kind = kind
        self.calls = Counter()
        self.lock = Lock()

    def generate_exercise(self, prompt, skills, *, feedback=None):
        alias = re.search(r"Mã ẩn danh: (HS-\d+)\.", prompt)[1]
        with self.lock:
            index = self.calls[alias]
            self.calls[alias] += 1
        return GeneratedExerciseCandidate(
            equation_text=self.script[min(index, len(self.script) - 1)]["text"],
            problem_kind=self.kind, difficulty_rank=5, primary_skill_key=None,
        )


def evaluate(case, catalog, exemplar):
    if case.get("unanchored"):
        # Keep the no-anchor path covered now that the demo anchors exist in the catalog.
        catalog = BatchCatalog(tuple(catalog.skills.values()), tuple(
            item.exercise for item in catalog.public if not item.exercise.exercise_key.startswith("anchor-")
        ))
    kind = case["kind"]
    script = case["script"]
    history = EvidenceSnapshot(AS_OF, (replace(exemplar, original_equation=case["history"]),) if "history" in case else ())
    assignments = defaultdict(list, {1: [structure(case["active"], kind)]} if "active" in case else {})
    provider = FixtureProvider(script, kind)
    service = BatchAuthoringService(PracticeService(None, authoring_provider=provider), FixtureLearners(history), None)
    rows = [
        dict(row_id=f"{student}:1", student_id=str(student), slot=1, skill_key=case["skill"],
             target_difficulty=case["rank"], problem_kind=kind)
        for student in range(1, 3 if case.get("second_row") else 2)
    ]
    draft = [
        dict(row_id="9:1", student_id="9", slot=1, equation_text=case["draft"], problem_kind=kind)
    ] if "draft" in case else []
    request = GenerateBatchRequest(rows=rows, draft_rows=draft)
    statuses = {entry["text"]: entry["stack"] for entry in script}
    fake_checks = []

    def stack(text, **kwargs):
        fake_checks.append(statuses[text])
        return StackSolve(statuses[text], solution="fixture" if statuses[text] == "ok" else None)

    started = monotonic()
    with (
        patch("server.src.modules.practice.batch_authoring.load_batch_catalog", return_value=catalog),
        patch("server.src.modules.practice.batch_authoring.load_assignment_comparisons", return_value=assignments),
        patch("server.src.modules.practice.service.solve_stack_equation", side_effect=stack),
    ):
        response = service.generate(SessionEvidence("fixture", "csrf", "POST"), request)
    ready = [row.exercise for row in response.rows if row.status == "ready"]
    codes = sorted(row.code for row in response.rows if row.status == "error")
    rubric = case.get("rubric")
    independent_matches = sum(
        bool(re.fullmatch(rubric, item.equation_text)) and item.problem_kind == case["kind"] for item in ready
    ) if rubric else 0
    anchor_matches = sum(item.anchored_difficulty == case["anchored_rank"] for item in ready)
    actual = codes[0] if codes else "ready"
    passed = (
        actual == case["expect"] and len(codes) == int(case["expect"] != "ready")
        and independent_matches == len(ready) and anchor_matches == len(ready)
        and all(item.target_difficulty == item.difficulty_rank == case["rank"] for item in ready)
    )
    return {
        "id": case["id"], "expected": case["expect"], "actual": actual, "passed": passed,
        "elapsed_ms": round((monotonic() - started) * 1000, 2),
        "provider_calls": sum(provider.calls.values()), "fake_stack_checks": fake_checks,
        "ready": [item.model_dump() for item in ready],
        "skill_kind_rubric_matches": independent_matches, "anchor_matches": anchor_matches,
        "comparison": case.get("comparison"), "duplicate_expected": case.get("duplicate_expected"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    catalog = fixture_catalog()
    history, _ = demo_history()
    exemplar = next(iter(history.values()))[0]
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    records = [evaluate(case, catalog, exemplar) for case in cases]
    checks = [status for row in records for status in row["fake_stack_checks"]]
    ready = [item for row in records for item in row["ready"]]
    duplication = defaultdict(Counter)
    for row in records:
        if row["comparison"]:
            expected, detected = row["duplicate_expected"], row["actual"].startswith("duplicate_")
            category = "true_positive" if expected else "false_positive"
            if not detected:
                category = "false_negative" if expected else "true_negative"
            duplication[row["comparison"]][category] += 1
    result = {
        "mode": "fake_gemini_fake_stack",
        "summary": {
            "cases": len(records), "passed": sum(row["passed"] for row in records),
            "fake_stack_accepted": sum(status == "ok" for status in checks), "fake_stack_checks": len(checks),
            "ready_rows": len(ready), "independent_skill_kind_matches": sum(row["skill_kind_rubric_matches"] for row in records),
            "anchored_targets_matched": sum(
                item["anchored_difficulty"] == item["target_difficulty"] for item in ready if item["has_difficulty_anchor"]
            ),
            "anchored_ready_rows": sum(item["has_difficulty_anchor"] for item in ready),
            "duplicates_by_scope": duplication,
        },
        "samples": records,
        "demo_planner": demo_coverage(catalog),
        "refine_fake": evaluate_refine(catalog),
        "refine_live": {"status": "not_run"},
    }
    options.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    refine = result["refine_fake"]
    print(f'Refine fake: {refine["passed"]}/{refine["cases"]}. Refine live: not run.')
    return 0 if result["summary"]["passed"] == len(records) and refine["passed"] == refine["cases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
