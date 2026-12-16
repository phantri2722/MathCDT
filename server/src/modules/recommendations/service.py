"""Sprint-1 practice order and next-exercise selection."""

from dataclasses import dataclass

from server.src.modules.adaptation.policy import select_next_exercise
from server.src.modules.adaptation.repository import AdaptationRepository
from server.src.modules.adaptation.service import derive_attempt_facts
from server.src.modules.practice.model import Exercise
from server.src.modules.practice.service import PracticeService

# ponytail: fixed order for the small bank; use content metadata when editors
# need to manage progression. This order is not a validated difficulty scale.
PRACTICE_ORDER = (
    "linear-two-step",
    "linear-distribute",
    "linear-both-sides",
    "linear-fraction",
)


@dataclass(frozen=True)
class Recommendation:
    exercise: Exercise | None
    reason_code: str
    explanation: str


class RecommendationService:
    def __init__(
        self, practice_service: PracticeService, adaptation: AdaptationRepository | None = None,
        *, mode: str = "baseline",
    ):
        if mode not in ("baseline", "targeted", "profile", "profile_continue") or (mode != "baseline" and adaptation is None):
            raise ValueError("Invalid recommendation adaptation configuration")
        self.practice_service = practice_service
        self.adaptation = adaptation
        self.mode = mode

    def recommend(self, owner_id: int) -> Recommendation:
        if self.mode == "baseline":
            return _baseline(self.practice_service.list_exercises(owner_id))
        inputs = self.adaptation.load_recommendation_inputs(owner_id)
        decision = select_next_exercise(
            inputs,
            PRACTICE_ORDER,
            use_profile=self.mode in ("profile", "profile_continue"),
            use_continue=self.mode == "profile_continue",
        )
        if decision:
            return Recommendation(decision.exercise, decision.reason_code, decision.explanation)
        fallback = _baseline(inputs.exercises)
        if fallback.exercise is None:
            return fallback
        context = "Chưa có dữ liệu luyện tập phù hợp để cá nhân hóa đề xuất. "
        if any(derive_attempt_facts(attempt).eligible for attempt in inputs.evidence.attempts):
            context = "Chưa tìm được đề xuất phù hợp dựa trên bài làm đã lưu. "
        return Recommendation(fallback.exercise, fallback.reason_code, context + fallback.explanation)


def _baseline(exercises: tuple[Exercise, ...]) -> Recommendation:
    by_key = {exercise.exercise_key: exercise for exercise in exercises}

    for key in PRACTICE_ORDER:
        exercise = by_key.get(key)
        if exercise is not None and not exercise.has_attempt:
            return Recommendation(
                exercise,
                "not_attempted",
                "Theo thứ tự luyện tập đã thiết lập, đây là bài tiếp theo bạn chưa bắt đầu.",
            )

    exercise = next((item for item in exercises if not item.has_attempt), None)
    if exercise is not None:
        return Recommendation(
            exercise,
            "fallback_not_attempted",
            "Bạn chưa bắt đầu bài này. Đây là đề xuất dự phòng từ các bài hiện có.",
        )
    if exercises:
        return Recommendation(
            None,
            "all_attempted",
            "Bạn đã bắt đầu tất cả bài hiện có. Bạn có thể mở danh sách để tiếp tục hoặc luyện lại.",
        )
    return Recommendation(
        None,
        "empty_bank",
        "Hiện chưa có bài tập khả dụng để đề xuất.",
    )
