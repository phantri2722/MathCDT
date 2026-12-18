"""Reviewed public examples and server-only comparison data for batch authoring."""

from collections import defaultdict
from dataclasses import dataclass

from server.src.modules.adaptation.repository import load_metadata
from server.src.modules.mathematics import ProblemKind
from server.src.modules.recommendations.embedding_store import EmbeddingStore
from server.src.modules.recommendations.embeddings import build_document, content_hash

from .batch_model import BatchRowSpec
from .batch_structure import Structure, cosine, curriculum_kind, is_duplicate, structural_distance, structure
from .model import Exercise, SkillSummary
from .repository import PracticeTransaction


@dataclass(frozen=True)
class PublicExample:
    exercise: Exercise
    structure: Structure
    vector: tuple[float, ...] = ()


class BatchCatalog:
    def __init__(
        self,
        skills: tuple[SkillSummary, ...],
        public: tuple[Exercise, ...],
        vectors: dict[int, tuple[float, ...]] | None = None,
    ):
        self.skills = {skill.skill_key: skill for skill in skills}
        self.public = tuple(
            PublicExample(exercise, structure(exercise.equation_text, exercise.problem_kind),
                          (vectors or {}).get(exercise.id, ()))
            for exercise in sorted(public, key=lambda item: item.id) if exercise.visibility == "public"
        )
        self.references = {item.exercise.id: item for item in self.public}
        self.by_skill = defaultdict(list)
        for example in self.public:
            key = example.exercise.primary_skill_key
            if key in self.skills:
                self.by_skill[key].append(example)

    def kinds(self, key: str) -> set[ProblemKind]:
        if key not in self.skills:
            return set()
        known = curriculum_kind(key)
        return {known} if known else {item.exercise.problem_kind for item in self.by_skill.get(key, ())}

    def supports(self, key: str, kind: ProblemKind, assume_pos: bool) -> bool:
        if kind not in self.kinds(key):
            return False
        if key == "pythagorean-length":
            return assume_pos
        return not assume_pos or kind == "equation"

    def anchors(self, key: str, kind: ProblemKind, assume_pos: bool) -> tuple[PublicExample, ...]:
        return tuple(
            item for item in self.by_skill.get(key, ())
            if item.exercise.problem_kind == kind and item.exercise.assume_pos == assume_pos
            and item.exercise.difficulty_rank in range(1, 6)
        )

    def levels(self, key: str, kind: ProblemKind, assume_pos: bool) -> set[int]:
        return {item.exercise.difficulty_rank for item in self.anchors(key, kind, assume_pos)}

    def _ordered_examples(
        self, spec: BatchRowSpec, reference_id: int | None, *, exact_level: bool = False,
    ) -> list[PublicExample]:
        reference = self.references.get(reference_id)
        anchors = self.anchors(spec.skill_key, spec.problem_kind, spec.assume_pos)
        if exact_level:
            anchors = tuple(item for item in anchors if item.exercise.difficulty_rank == spec.target_difficulty)
        return sorted(anchors, key=lambda item: (
            abs(item.exercise.difficulty_rank - spec.target_difficulty),
            structural_distance(item.structure, reference.structure) if reference else 0,
            -cosine(item.vector, reference.vector) if reference else 0,
            item.exercise.id,
        ))

    def _select_unique_equations(self, examples: list[PublicExample], limit: int) -> list[str]:
        selected = []
        for item in examples:
            if not any(is_duplicate(item.structure, other.structure, public_similarity=cosine(item.vector, other.vector))
                       for other in selected):
                selected.append(item)
            if len(selected) == limit:
                break
        return [item.exercise.equation_text for item in selected]

    def prompt_examples(self, spec: BatchRowSpec, reference_id: int | None) -> list[str]:
        return self._select_unique_equations(self._ordered_examples(spec, reference_id), 3)

    def same_level_examples(self, spec: BatchRowSpec, reference_id: int | None = None) -> list[str]:
        return self._select_unique_equations(self._ordered_examples(spec, reference_id, exact_level=True), 2)

    def match_anchor(self, spec: BatchRowSpec, parsed: Structure, reference_id: int | None) -> PublicExample | None:
        reference = self.references.get(reference_id)
        candidates = [
            (structural_distance(parsed, item.structure), item)
            for item in self.anchors(spec.skill_key, spec.problem_kind, spec.assume_pos)
            if parsed.estimate == item.structure.estimate
        ]
        if not candidates:
            return None
        distance, match = min(candidates, key=lambda pair: (
            pair[0],
            abs(pair[1].exercise.difficulty_rank - spec.target_difficulty),
            -cosine(reference.vector, pair[1].vector) if reference else 0,
            pair[1].exercise.id,
        ))
        return match if distance <= 4 else None


def load_batch_catalog(cursor, embeddings: EmbeddingStore, *, load_vectors: bool) -> BatchCatalog:
    skills = PracticeTransaction(cursor).list_active_skills()
    cursor.execute(
        """
        select e.id, e.exercise_key, e.equation_text, e.problem_kind, e.assume_pos, e.statement,
               e.difficulty_rank, s.skill_key as primary_skill_key
        from exercises e
        left join exercise_skills es on es.exercise_id = e.id and es.is_primary
        left join skills s on s.id = es.skill_id and s.retired_at is null
        where e.visibility = 'public' and e.reviewed_at is not null and e.retired_at is null
        order by e.id
        """
    )
    public = tuple(Exercise(**row, has_attempt=False, completed=False) for row in cursor.fetchall())
    vectors = {}
    if load_vectors:
        # Some local databases predate the optional embedding table.
        cursor.execute("select to_regclass('exercise_embeddings') as table_name")
        if cursor.fetchone()["table_name"] is not None:
            metadata = load_metadata(cursor, [item.id for item in public])
            expected = {item.id: content_hash(build_document(item, metadata[item.id])) for item in public}
            vectors = embeddings.load(expected, cursor=cursor)
    return BatchCatalog(skills, public, vectors)


def load_assignment_comparisons(
    cursor, actor_id: int | None, student_ids: list[int], *, include_attempts: bool = False,
):
    cursor.execute(
        """
        select ea.student_id, e.equation_text, e.problem_kind
        from exercise_assignments ea join exercises e on e.id = ea.exercise_id
        where ea.student_id = any(%s) and ea.revoked_at is null and e.retired_at is null
        union
        select null, equation_text, problem_kind from exercises
        where author_id = %s and visibility = 'assigned' and retired_at is null
        union
        select owner_id, original_equation, problem_kind from practice_attempts
        where %s and owner_id = any(%s) and hidden_at is null
        """,
        (student_ids, actor_id, include_attempts, student_ids),
    )
    result = defaultdict(list)
    for row in cursor.fetchall():
        result[row["student_id"]].append(structure(row["equation_text"], row["problem_kind"]))
    return result
