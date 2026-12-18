"""Account, exercise, assignment, and attempt data for the MathCDT demo."""

from dataclasses import dataclass


VERIFIED_STUDENTS: tuple[str, ...] = (
    "an.nguyen@student.mathcdt.dev",
    "binh.tran@student.mathcdt.dev",
    "chi.le@student.mathcdt.dev",
    "dung.pham@student.mathcdt.dev",
    "em.hoang@student.mathcdt.dev",
    "giang.vu@student.mathcdt.dev",
    "ha.vo@student.mathcdt.dev",
    "hieu.dang@student.mathcdt.dev",
    "khanh.bui@student.mathcdt.dev",
    "lan.do@student.mathcdt.dev",
    "linh.ngo@student.mathcdt.dev",
    "long.duong@student.mathcdt.dev",
    "mai.ly@student.mathcdt.dev",
    "minh.truong@student.mathcdt.dev",
    "nam.phan@student.mathcdt.dev",
    "nga.dinh@student.mathcdt.dev",
    "ngoc.huynh@student.mathcdt.dev",
    "nhung.cao@student.mathcdt.dev",
    "phong.trinh@student.mathcdt.dev",
    "phuc.ta@student.mathcdt.dev",
    "phuong.luong@student.mathcdt.dev",
    "quang.mai@student.mathcdt.dev",
    "son.chu@student.mathcdt.dev",
    "tam.la@student.mathcdt.dev",
    "thao.kieu@student.mathcdt.dev",
    "trang.ton@student.mathcdt.dev",
    "tuan.ha@student.mathcdt.dev",
    "yen.chau@student.mathcdt.dev",
)

UNVERIFIED_STUDENTS: tuple[str, ...] = (
    "quan.unverified@student.mathcdt.dev",
    "vy.unverified@student.mathcdt.dev",
)

SECONDARY_TEACHER = "teacher2@mathcdt.dev"
PRIMARY_TEACHER = "teacher@mathcdt.dev"
DEFAULT_STUDENT = "student@mathcdt.dev"


@dataclass(frozen=True)
class StudentArchetype:
    group_code: str
    group_name: str
    summary_vi: str


STUDENT_PROFILES: dict[str, StudentArchetype] = {
    # Nhóm A: Yếu / Mất gốc Đại số cơ bản (5 HS)
    "chi.le@student.mathcdt.dev": StudentArchetype(
        "A", "Yếu / Mất gốc Đại số cơ bản",
        "Làm được phương trình 1 bước nhưng lặp lại nhiều lần lỗi chuyển vế sai dấu và bỏ sót hạng tử khi phân phối.",
    ),
    "dung.pham@student.mathcdt.dev": StudentArchetype(
        "A", "Yếu / Mất gốc Đại số cơ bản",
        "Vững 1 bước cơ bản; yếu cả hằng đẳng thức lẫn phân phối có dấu âm và chuyển vế sau khai triển.",
    ),
    "giang.vu@student.mathcdt.dev": StudentArchetype(
        "A", "Yếu / Mất gốc Đại số cơ bản",
        "Vững phương trình 1 bước; hổng kiến thức phân số (cộng mẫu số, khử mẫu) và thu gọn hai vế.",
    ),
    "hieu.dang@student.mathcdt.dev": StudentArchetype(
        "A", "Yếu / Mất gốc Đại số cơ bản",
        "Vững 1 bước cơ bản; hay nhầm hàng thập phân, trường hợp vô nghiệm và cộng nhầm hệ số hai vế.",
    ),
    "khanh.bui@student.mathcdt.dev": StudentArchetype(
        "A", "Yếu / Mất gốc Đại số cơ bản",
        "Yếu số học cơ bản (ƯCLN, BCNN, phân tích thừa số nguyên tố) và sai dấu chuyển vế.",
    ),
    # Nhóm B: Phụ thuộc trợ giảng AI (4 HS)
    "lan.do@student.mathcdt.dev": StudentArchetype(
        "B", "Phụ thuộc trợ giảng AI",
        "Đã có 3 lượt hỏi trợ giảng AI trên kỹ năng nhân phân phối, sửa đúng sau gợi ý nhưng chưa tự giải độc lập.",
    ),
    "linh.ngo@student.mathcdt.dev": StudentArchetype(
        "B", "Phụ thuộc trợ giảng AI",
        "Đã có 4 lượt hỏi trợ giảng AI trên kỹ năng khai triển đa thức, chưa có bài tự giải độc lập.",
    ),
    "long.duong@student.mathcdt.dev": StudentArchetype(
        "B", "Phụ thuộc trợ giảng AI",
        "Đã có 3 lượt hỏi trợ giảng AI trên phương trình bậc hai (thường thiếu nghiệm âm trước khi được nhắc).",
    ),
    "mai.ly@student.mathcdt.dev": StudentArchetype(
        "B", "Phụ thuộc trợ giảng AI",
        "Đã có 3 lượt hỏi trợ giảng AI trên phương trình chứa phân số (gồm bài do teacher2 giao).",
    ),
    # Nhóm C: Trung bình / Tiến bộ dần nhưng còn lỗ hổng cục bộ (5 HS)
    DEFAULT_STUDENT: StudentArchetype(
        "C", "Trung bình / Lỗ hổng cục bộ",
        "Tài khoản HS mặc định: vững bậc nhất cơ bản; gần đây vướng phương trình bậc hai và trị tuyệt đối.",
    ),
    "binh.tran@student.mathcdt.dev": StudentArchetype(
        "C", "Trung bình / Lỗ hổng cục bộ",
        "Tiến bộ rõ ở phương trình phân phối (từng sai rồi tự sửa); hiện vướng phương trình hữu tỉ và phân tích nhân tử.",
    ),
    "em.hoang@student.mathcdt.dev": StudentArchetype(
        "C", "Trung bình / Lỗ hổng cục bộ",
        "Vững phương trình bậc nhất & khai triển; đang làm dở bài công khai và vướng bất phương trình bậc hai.",
    ),
    "minh.truong@student.mathcdt.dev": StudentArchetype(
        "C", "Trung bình / Lỗ hổng cục bộ",
        "Đã khắc phục lỗi chuyển vế bậc nhất, làm được Pythagore; hiện vướng hệ phương trình 2 ẩn.",
    ),
    "nam.phan@student.mathcdt.dev": StudentArchetype(
        "C", "Trung bình / Lỗ hổng cục bộ",
        "Vững cơ bản và phân tích nhân tử; hiện nhầm công thức diện tích hình tròn và số hạng cấp số cộng.",
    ),
    # Nhóm D: Khá / Đang mở rộng chuyên đề THPT (5 HS)
    "nga.dinh@student.mathcdt.dev": StudentArchetype(
        "D", "Khá / Chuyên đề THPT",
        "Vững Đại số và đạo hàm đa thức; đang luyện đạo hàm tích và nguyên hàm (còn lỗi quy tắc tích & hệ số nguyên hàm).",
    ),
    "ngoc.huynh@student.mathcdt.dev": StudentArchetype(
        "D", "Khá / Chuyên đề THPT",
        "Vững phép toán tập hợp & cộng vectơ; đang vướng tích vô hướng và dấu nguyên hàm lượng giác.",
    ),
    "nhung.cao@student.mathcdt.dev": StudentArchetype(
        "D", "Khá / Chuyên đề THPT",
        "Thành thạo phương trình mũ; đang vướng đổi dạng logarit và hệ cấp số cộng.",
    ),
    "phong.trinh@student.mathcdt.dev": StudentArchetype(
        "D", "Khá / Chuyên đề THPT",
        "Vững phân số, ƯCLN/BCNN; đang luyện chuyên đề căn thức (còn lỗi rút gọn, trục căn và cộng căn).",
    ),
    "phuong.luong@student.mathcdt.dev": StudentArchetype(
        "D", "Khá / Chuyên đề THPT",
        "Vững giai thừa và Đại số cơ bản; đang vướng tổ hợp và xác suất.",
    ),
    # Nhóm E: Giỏi / Sẵn sàng thử thách nâng cao (4 HS)
    "an.nguyen@student.mathcdt.dev": StudentArchetype(
        "E", "Giỏi / Thử thách nâng cao",
        "Hoàn thành 10 bài độc lập độ khó 2–3 (đa bước, hệ PT, bất PT, đạo hàm tích) với độ chính xác 100%.",
    ),
    "ha.vo@student.mathcdt.dev": StudentArchetype(
        "E", "Giỏi / Thử thách nâng cao",
        "Hoàn thành 9 bài độc lập độ khó 2–3 (phân số đa bước, bậc hai, logarit, nguyên hàm) không cần trợ giúp.",
    ),
    "quang.mai@student.mathcdt.dev": StudentArchetype(
        "E", "Giỏi / Thử thách nâng cao",
        "Hoàn thành 8 bài độc lập trải đều Đại số nâng cao, căn thức, đạo hàm và vectơ.",
    ),
    "son.chu@student.mathcdt.dev": StudentArchetype(
        "E", "Giỏi / Thử thách nâng cao",
        "Hoàn thành 8 bài độc lập trải đều đa bước, số học, xác suất, nguyên hàm lượng giác và tập hợp.",
    ),
    # Nhóm F: Cold-start & Nghỉ học lâu ngày (6 HS)
    "phuc.ta@student.mathcdt.dev": StudentArchetype(
        "F", "Cold-start (Mới tinh)",
        "Chưa có bài làm và chưa được giao bài — dùng để demo khởi tạo lộ trình cho học sinh mới.",
    ),
    "tam.la@student.mathcdt.dev": StudentArchetype(
        "F", "Cold-start (Mới tinh)",
        "Chưa có bài làm và chưa được giao bài — dùng để demo khởi tạo lộ trình cho học sinh mới.",
    ),
    "thao.kieu@student.mathcdt.dev": StudentArchetype(
        "F", "Cold-start (Mới tinh)",
        "Chưa có bài làm và chưa được giao bài — dùng để demo khởi tạo lộ trình cho học sinh mới.",
    ),
    "trang.ton@student.mathcdt.dev": StudentArchetype(
        "F", "Nghỉ học lâu / Quá hạn",
        "Hoạt động gần nhất cách đây > 3 tuần; đang có 1 bài giao quá hạn chưa làm.",
    ),
    "tuan.ha@student.mathcdt.dev": StudentArchetype(
        "F", "Nghỉ học lâu / Quá hạn",
        "Hoạt động gần nhất cách đây ~3 tuần; đang có 1 bài giao quá hạn chưa làm.",
    ),
    "yen.chau@student.mathcdt.dev": StudentArchetype(
        "F", "Nghỉ học lâu / Quá hạn",
        "Hoạt động gần nhất cách đây ~3 tuần; có 1 bài làm dở cũ và 1 bài giao quá hạn.",
    ),
    # Nhóm G: Chưa xác thực email (2 HS)
    "quan.unverified@student.mathcdt.dev": StudentArchetype(
        "G", "Chưa xác thực email",
        "Tài khoản chưa xác thực email — bị khóa chọn khi giao bài.",
    ),
    "vy.unverified@student.mathcdt.dev": StudentArchetype(
        "G", "Chưa xác thực email",
        "Tài khoản chưa xác thực email — bị khóa chọn khi giao bài.",
    ),
}


@dataclass(frozen=True)
class ExerciseSpec:
    exercise_key: str
    equation_text: str
    problem_kind: str
    visibility: str
    difficulty_rank: int
    primary_skill_key: str
    statement: str


@dataclass(frozen=True)
class AssignmentSpec:
    assigner_email: str
    student_email: str
    exercise_key: str
    due_hours: int
    note: str
    assigned_days_ago: float = 1.0


@dataclass(frozen=True)
class TutorExchangeSpec:
    after_step_idx: int
    help_level: str
    question: str
    message: str


@dataclass(frozen=True)
class AttemptSpec:
    student_email: str
    exercise_key: str
    expected_completed: bool
    steps: tuple[tuple[int, str], ...]
    days_ago: float = 1.0
    tutor_exchanges: tuple[TutorExchangeSpec, ...] = ()


TEACHER_EXERCISES: tuple[ExerciseSpec, ...] = (
    ExerciseSpec(
        exercise_key="demo-teacher-assigned-1",
        equation_text="4*(x - 2) = 12",
        problem_kind="equation",
        visibility="assigned",
        difficulty_rank=2,
        primary_skill_key="linear-equation-distribution",
        statement="Giải phương trình bậc nhất có dấu ngoặc (bài giao riêng của lớp).",
    ),
    ExerciseSpec(
        exercise_key="demo-teacher-assigned-2",
        equation_text="(x + 4)^2",
        problem_kind="expand",
        visibility="assigned",
        difficulty_rank=2,
        primary_skill_key="polynomial-expansion",
        statement="Khai triển và rút gọn hằng đẳng thức (bài tập về nhà tuần này).",
    ),
    ExerciseSpec(
        exercise_key="demo-teacher-public-1",
        equation_text="6*x - 7 = 2*x + 9",
        problem_kind="equation",
        visibility="public",
        difficulty_rank=2,
        primary_skill_key="linear-equation-both-sides",
        statement="Giải phương trình có ẩn ở cả hai vế (giảng viên bổ sung vào ngân hàng chung).",
    ),
)


ASSIGNMENTS: tuple[AssignmentSpec, ...] = (
    # Completed assignments
    AssignmentSpec(
        PRIMARY_TEACHER, "an.nguyen@student.mathcdt.dev", "demo-teacher-assigned-1", 72,
        "Làm đầy đủ các bước nhân phân phối trước khi chuyển vế.", assigned_days_ago=6.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "an.nguyen@student.mathcdt.dev", "demo-teacher-assigned-2", 96,
        "Nhớ áp dụng đúng hằng đẳng thức bình phương của một tổng.", assigned_days_ago=5.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "ha.vo@student.mathcdt.dev", "demo-teacher-assigned-1", 72,
        "Kiểm tra lại dấu khi mở ngoặc.", assigned_days_ago=6.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, DEFAULT_STUDENT, "demo-teacher-assigned-1", 48,
        "Bài tập khởi động đầu tuần.", assigned_days_ago=5.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "binh.tran@student.mathcdt.dev", "linear-distribute", 48,
        "Ôn lại phép nhân phân phối.", assigned_days_ago=10.0,
    ),
    # In-progress assignments (due soon)
    AssignmentSpec(
        PRIMARY_TEACHER, "binh.tran@student.mathcdt.dev", "demo-teacher-assigned-2", 24,
        "Hoàn thành trước buổi học ngày mai.", assigned_days_ago=2.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "chi.le@student.mathcdt.dev", "linear-two-step", 18,
        "Chú ý đổi dấu khi chuyển hằng số sang vế phải.", assigned_days_ago=3.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "dung.pham@student.mathcdt.dev", "poly-expand-square", 30,
        "Đừng quên hạng tử 2ab khi khai triển.", assigned_days_ago=2.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, DEFAULT_STUDENT, "demo-teacher-assigned-2", 36,
        "Tiếp tục hoàn thiện bài khai triển.", assigned_days_ago=2.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "em.hoang@student.mathcdt.dev", "demo-teacher-public-1", 24,
        "Chuyển các hạng tử chứa x về cùng một vế.", assigned_days_ago=2.0,
    ),
    # Not-started assignments
    AssignmentSpec(
        PRIMARY_TEACHER, DEFAULT_STUDENT, "demo-teacher-public-1", 72,
        "Thử giải phương trình có ẩn ở hai vế.", assigned_days_ago=1.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "giang.vu@student.mathcdt.dev", "demo-teacher-assigned-1", 48,
        "Nộp trước tối thứ Sáu.", assigned_days_ago=1.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "hieu.dang@student.mathcdt.dev", "demo-teacher-assigned-2", 72,
        "Ôn tập hằng đẳng thức đáng nhớ.", assigned_days_ago=1.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "khanh.bui@student.mathcdt.dev", "linear-both-sides", 96,
        "Trình bày rõ từng bước biến đổi.", assigned_days_ago=1.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "lan.do@student.mathcdt.dev", "poly-factor-diff-squares", 120,
        "Nhận diện dạng hiệu hai bình phương.", assigned_days_ago=1.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "linh.ngo@student.mathcdt.dev", "demo-teacher-assigned-1", 48,
        "Bài luyện tập bổ trợ.", assigned_days_ago=1.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "long.duong@student.mathcdt.dev", "calc-diff-poly", 144,
        "Áp dụng công thức đạo hàm đa thức.", assigned_days_ago=1.0,
    ),
    # Secondary teacher assignment (now completed with AI tutor help by mai.ly)
    AssignmentSpec(
        SECONDARY_TEACHER, "mai.ly@student.mathcdt.dev", "linear-fraction", 96,
        "Bài luyện tập phân số của cô giáo phụ.", assigned_days_ago=4.0,
    ),
    # Overdue assignments for Group F (inactive students)
    AssignmentSpec(
        PRIMARY_TEACHER, "trang.ton@student.mathcdt.dev", "demo-teacher-assigned-1", -96,
        "Bài tập tuần trước (đã quá hạn, cần nhắc học sinh làm lại).", assigned_days_ago=14.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "tuan.ha@student.mathcdt.dev", "demo-teacher-assigned-2", -72,
        "Bài tập hằng đẳng thức (đã quá hạn).", assigned_days_ago=12.0,
    ),
    AssignmentSpec(
        PRIMARY_TEACHER, "yen.chau@student.mathcdt.dev", "demo-teacher-public-1", -48,
        "Bài tập phương trình hai vế (đã quá hạn).", assigned_days_ago=10.0,
    ),
)


ATTEMPTS: tuple[AttemptSpec, ...] = (
    # =========================================================================
    # EXISTING V1 ATTEMPTS (26 pairs — DO NOT MODIFY STEP LISTS!)
    # =========================================================================
    AttemptSpec(
        "an.nguyen@student.mathcdt.dev", "demo-teacher-assigned-1", True,
        ((1, "4*x - 8 = 12"), (2, "4*x = 20"), (3, "x = 5")), days_ago=5.5,
    ),
    AttemptSpec(
        "an.nguyen@student.mathcdt.dev", "demo-teacher-assigned-2", True,
        ((1, "x^2 + 8*x + 16"),), days_ago=4.5,
    ),
    AttemptSpec(
        "an.nguyen@student.mathcdt.dev", "linear-both-sides", True,
        ((1, "3*x+2=11"), (2, "3*x=9"), (3, "x=3")), days_ago=22.0,
    ),
    AttemptSpec(
        "an.nguyen@student.mathcdt.dev", "poly-factor-diff-squares", True,
        ((1, "(x - 2)*(x + 2)"),), days_ago=18.0,
    ),
    AttemptSpec(
        "an.nguyen@student.mathcdt.dev", "calc-diff-poly", True,
        ((1, "3*x^2 + 6*x"),), days_ago=12.0,
    ),
    AttemptSpec(
        "ha.vo@student.mathcdt.dev", "demo-teacher-assigned-1", True,
        ((1, "4*x - 8 = 12"), (2, "4*x = 20"), (3, "x = 5")), days_ago=5.5,
    ),
    AttemptSpec(
        "ha.vo@student.mathcdt.dev", "linear-fraction", True,
        ((1, "x/2=3"), (2, "x=6")), days_ago=21.0,
    ),
    AttemptSpec(
        "ha.vo@student.mathcdt.dev", "num-fraction-add", True,
        ((1, "5/6"),), days_ago=17.0,
    ),
    AttemptSpec(
        "ha.vo@student.mathcdt.dev", "exp-basic-1", True,
        ((1, "2^x = 2^3"), (2, "x = 3")), days_ago=11.0,
    ),
    AttemptSpec(
        DEFAULT_STUDENT, "demo-teacher-assigned-1", True,
        ((1, "4*x - 8 = 12"), (2, "4*x = 20"), (3, "x = 5")), days_ago=4.5,
    ),
    AttemptSpec(
        DEFAULT_STUDENT, "linear-one-step-add", True,
        ((1, "x=5"),), days_ago=24.0,
    ),
    AttemptSpec(
        DEFAULT_STUDENT, "demo-teacher-assigned-2", False,
        ((1, "x^2 + 16"),), days_ago=1.5,
    ),
    AttemptSpec(
        "binh.tran@student.mathcdt.dev", "linear-distribute", True,
        ((1, "2*x+3=10"), (1, "2*x+6=10"), (2, "2*x=4"), (3, "x=2")), days_ago=9.5,
    ),
    AttemptSpec(
        "binh.tran@student.mathcdt.dev", "demo-teacher-assigned-2", False,
        ((1, "x^2 + 4*x + 16"),), days_ago=1.2,
    ),
    AttemptSpec(
        "binh.tran@student.mathcdt.dev", "linear-one-step-add", True,
        ((1, "x=5"),), days_ago=25.0,
    ),
    AttemptSpec(
        "chi.le@student.mathcdt.dev", "linear-two-step", False,
        ((1, "3*x=2"),), days_ago=2.5,
    ),
    AttemptSpec(
        "chi.le@student.mathcdt.dev", "linear-two-step-neg-coeff", False,
        ((1, "-2*x=22"),), days_ago=1.2,
    ),
    AttemptSpec(
        "dung.pham@student.mathcdt.dev", "poly-expand-square", False,
        ((1, "x^2 + 1"),), days_ago=1.5,
    ),
    AttemptSpec(
        "dung.pham@student.mathcdt.dev", "poly-factor-diff-squares", False,
        ((1, "(x - 2)^2"),), days_ago=0.8,
    ),
    AttemptSpec(
        "em.hoang@student.mathcdt.dev", "demo-teacher-public-1", False,
        ((1, "4*x - 7 = 9"),), days_ago=1.0,
    ),
    AttemptSpec(
        "em.hoang@student.mathcdt.dev", "poly-expand-square-minus", True,
        ((1, "x^2 - 6*x + 9"),), days_ago=14.0,
    ),
    AttemptSpec(
        "minh.truong@student.mathcdt.dev", "linear-two-step", True,
        ((1, "3*x=2"), (1, "3*x=12"), (2, "x=4")), days_ago=15.0,
    ),
    AttemptSpec(
        "minh.truong@student.mathcdt.dev", "linear-both-sides", False,
        ((1, "3*x+2=11"),), days_ago=3.0,
    ),
    AttemptSpec(
        "nam.phan@student.mathcdt.dev", "poly-expand-square", True,
        ((1, "x^2 + 2*x + 1"),), days_ago=13.0,
    ),
    AttemptSpec(
        "nam.phan@student.mathcdt.dev", "linear-fraction", False,
        ((1, "x/2=5"),), days_ago=5.0,
    ),
    AttemptSpec(
        "ngoc.huynh@student.mathcdt.dev", "vec-add-2d", True,
        ((1, "[4, 6]"),), days_ago=9.0,
    ),

    # =========================================================================
    # NEW EXPANDED ATTEMPTS — NHÓM A (Yếu / Mất gốc Đại số cơ bản)
    # =========================================================================
    # chi.le: 1-step ok, repeated sign-transfer + distribution errors
    AttemptSpec("chi.le@student.mathcdt.dev", "linear-one-step-add", True, ((1, "x=5"),), days_ago=22.0),
    AttemptSpec("chi.le@student.mathcdt.dev", "linear-one-step-sub", True, ((1, "x=-5"),), days_ago=20.0),
    AttemptSpec("chi.le@student.mathcdt.dev", "linear-two-step-zero", False, ((1, "5*x=-30"),), days_ago=0.5),
    AttemptSpec("chi.le@student.mathcdt.dev", "linear-distribute", False, ((1, "2*x+3=10"),), days_ago=0.4),

    # dung.pham: 1-step ok, distribution sign & negative constant errors
    AttemptSpec("dung.pham@student.mathcdt.dev", "linear-one-step-add", True, ((1, "x=5"),), days_ago=21.0),
    AttemptSpec("dung.pham@student.mathcdt.dev", "linear-distribute", False, ((1, "2*x+6=10"), (2, "2*x=16")), days_ago=2.5),
    AttemptSpec("dung.pham@student.mathcdt.dev", "linear-distribute-neg", False, ((1, "-3*x-4=18"),), days_ago=0.4),

    # giang.vu: 1-step ok, fraction & both-sides errors
    AttemptSpec("giang.vu@student.mathcdt.dev", "linear-one-step-add", True, ((1, "x=5"),), days_ago=23.0),
    AttemptSpec("giang.vu@student.mathcdt.dev", "linear-one-step-zero", True, ((1, "x=0"),), days_ago=21.0),
    AttemptSpec("giang.vu@student.mathcdt.dev", "linear-fraction", False, ((1, "x=3"),), days_ago=4.0),
    AttemptSpec("giang.vu@student.mathcdt.dev", "num-fraction-add", False, ((1, "2/5"),), days_ago=2.0),
    AttemptSpec("giang.vu@student.mathcdt.dev", "linear-both-sides", False, ((1, "7*x=9"),), days_ago=0.6),

    # hieu.dang: 1-step ok, decimal, empty solution & both-sides errors
    AttemptSpec("hieu.dang@student.mathcdt.dev", "linear-one-step-sub", True, ((1, "x=-5"),), days_ago=22.0),
    AttemptSpec("hieu.dang@student.mathcdt.dev", "linear-one-step-fraction", True, ((1, "x=7/3"),), days_ago=20.0),
    AttemptSpec("hieu.dang@student.mathcdt.dev", "linear-decimal-simple", False, ((1, "x=60"),), days_ago=3.5),
    AttemptSpec("hieu.dang@student.mathcdt.dev", "linear-special-empty-simple", False, ((1, "x=0"),), days_ago=1.5),
    AttemptSpec("hieu.dang@student.mathcdt.dev", "linear-both-sides-neg", False, ((1, "9*x=-15"),), days_ago=0.5),

    # khanh.bui: 1-step ok, number theory (gcd/lcm/prime) & balance errors
    AttemptSpec("khanh.bui@student.mathcdt.dev", "linear-one-step-add", True, ((1, "x=5"),), days_ago=22.0),
    AttemptSpec("khanh.bui@student.mathcdt.dev", "num-gcd-basic", False, ((1, "72"),), days_ago=5.0),
    AttemptSpec("khanh.bui@student.mathcdt.dev", "num-lcm-basic", False, ((1, "12"),), days_ago=3.0),
    AttemptSpec("khanh.bui@student.mathcdt.dev", "num-prime-factor-360", False, ((1, "2^2*3^2*5"),), days_ago=1.5),
    AttemptSpec("khanh.bui@student.mathcdt.dev", "linear-two-step", False, ((1, "3*x=2"),), days_ago=0.5),

    # =========================================================================
    # NHÓM B (Phụ thuộc trợ giảng AI — >=3 published teaching offers + 0 independent mastery on target skill)
    # =========================================================================
    # lan.do: target skill = linear-equation-distribution (3 offers)
    AttemptSpec("lan.do@student.mathcdt.dev", "linear-one-step-add", True, ((1, "x=5"),), days_ago=19.0),
    AttemptSpec(
        "lan.do@student.mathcdt.dev", "linear-distribute", True,
        ((1, "2*x+3=10"), (1, "2*x+6=10"), (2, "2*x=4"), (3, "x=2")),
        days_ago=6.0,
        tutor_exchanges=(
            TutorExchangeSpec(1, "concept", "Tại sao 2*(x+3) không phải là 2*x+3?", "Khi nhân một số với biểu thức trong ngoặc, em cần nhân số đó với từng hạng tử bên trong ngoặc."),
            TutorExchangeSpec(1, "hint", "Vậy 2 nhân với 3 bằng mấy ạ?", "Em thử tính 2*x + 2*3 ở vế trái rồi viết lại phương trình nhé."),
        ),
    ),
    AttemptSpec(
        "lan.do@student.mathcdt.dev", "linear-distribute-neg", True,
        ((1, "-3*x-4=18"), (1, "-3*x+12=18"), (2, "-3*x=6"), (3, "x=-2")),
        days_ago=2.0,
        tutor_exchanges=(
            TutorExchangeSpec(1, "hint", "Dấu trừ phía trước làm em hay nhầm, gợi ý giúp em bước đầu.", "Em nhân cả x và -4 với -3: (-3)*(-4) = +12 nhé."),
        ),
    ),

    # linh.ngo: target skill = polynomial-expansion (4 offers)
    AttemptSpec("linh.ngo@student.mathcdt.dev", "linear-two-step", True, ((1, "3*x=12"), (2, "x=4")), days_ago=18.0),
    AttemptSpec(
        "linh.ngo@student.mathcdt.dev", "poly-expand-square", True,
        ((1, "x^2+1"), (1, "x^2+2*x+1")),
        days_ago=7.0,
        tutor_exchanges=(
            TutorExchangeSpec(1, "concept", "Em bình phương từng số hạng sao vẫn sai ạ?", "Hằng đẳng thức (a+b)^2 có ba hạng tử: a^2 + 2ab + b^2, không chỉ a^2 + b^2."),
            TutorExchangeSpec(1, "hint", "Hạng tử ở giữa tính thế nào ạ?", "Với a = x và b = 1, hạng tử chéo là 2*x*1."),
        ),
    ),
    AttemptSpec(
        "linh.ngo@student.mathcdt.dev", "poly-expand-square-minus", True,
        ((1, "x^2+9"), (1, "x^2-6*x+9")),
        days_ago=4.0,
        tutor_exchanges=(
            TutorExchangeSpec(1, "hint", "Bài (x-3)^2 em lại quên mất phần giữa, nhắc giúp em.", "Áp dụng (a-b)^2 = a^2 - 2ab + b^2 với a = x, b = 3 nhé."),
        ),
    ),
    AttemptSpec(
        "linh.ngo@student.mathcdt.dev", "poly-expand-square-5", True,
        ((1, "x^2+25"), (1, "x^2+10*x+25")),
        days_ago=1.0,
        tutor_exchanges=(
            TutorExchangeSpec(1, "worked_step", "Cho em xem bước biến đổi cho (x+5)^2 với ạ.", "Ta viết (x+5)^2 = x^2 + 2*x*5 + 5^2, sau đó rút gọn các hệ số."),
        ),
    ),

    # long.duong: target skill = quadratic-equation (3 offers)
    AttemptSpec("long.duong@student.mathcdt.dev", "linear-both-sides", True, ((1, "3*x+2=11"), (2, "3*x=9"), (3, "x=3")), days_ago=17.0),
    AttemptSpec(
        "long.duong@student.mathcdt.dev", "stack-quad-irrational", True,
        ((1, "x=sqrt(2)"), (1, "x=sqrt(2) or x=-sqrt(2)")),
        days_ago=5.0,
        tutor_exchanges=(
            TutorExchangeSpec(1, "concept", "x^2 = 2 thì lấy căn ra sqrt(2) chưa đủ sao ạ?", "Phương trình bậc hai x^2 = k (k > 0) luôn có hai nghiệm đối nhau: cộng và trừ căn bậc hai."),
            TutorExchangeSpec(1, "hint", "Vậy nghiệm còn lại viết như thế nào ạ?", "Em dùng từ khóa 'or' để ghi cả hai nghiệm x = sqrt(2) và nghiệm âm nhé."),
        ),
    ),
    AttemptSpec(
        "long.duong@student.mathcdt.dev", "adaptive-quadratic-equation-1", True,
        ((1, "x=sqrt(3)"), (1, "x=sqrt(3) or x=-sqrt(3)")),
        days_ago=1.5,
        tutor_exchanges=(
            TutorExchangeSpec(1, "hint", "Em lại quên mất dạng đủ của nghiệm x^2 = 3.", "Kiểm tra lại cả giá trị âm có bình phương bằng 3 nhé."),
        ),
    ),

    # mai.ly: target skill = linear-equation-fractions (3 offers, includes teacher2's assignment)
    AttemptSpec("mai.ly@student.mathcdt.dev", "linear-two-step", True, ((1, "3*x=12"), (2, "x=4")), days_ago=16.0),
    AttemptSpec(
        "mai.ly@student.mathcdt.dev", "linear-fraction", True,
        ((1, "x=3"), (1, "x/2=3"), (2, "x=6")),
        days_ago=3.5,
        tutor_exchanges=(
            TutorExchangeSpec(1, "concept", "Em chuyển +1 sang vế phải thành 3 rồi sao x=3 lại sai?", "Vì ở vế trái đang là x/2 chứ chưa phải x; em cần tách riêng từng bước."),
            TutorExchangeSpec(1, "hint", "Vậy bước 1 em giữ x/2=3 trước rồi mới nhân 2 phải không?", "Đúng rồi, giữ x/2 = 3 trước rồi nhân cả hai vế với 2."),
        ),
    ),
    AttemptSpec(
        "mai.ly@student.mathcdt.dev", "linear-fraction-grouped", True,
        ((1, "x+5=4"), (1, "x+5=12"), (2, "x=7")),
        days_ago=1.0,
        tutor_exchanges=(
            TutorExchangeSpec(1, "hint", "Em bỏ mẫu 3 đi thì vế phải giữ nguyên 4 ạ?", "Khi nhân cả hai vế với 3 để khử mẫu, em phải nhân cả vế phải 4*3 = 12 nhé."),
        ),
    ),

    # =========================================================================
    # NHÓM C (Trung bình / Tiến bộ dần nhưng còn lỗ hổng cục bộ)
    # =========================================================================
    # student@mathcdt.dev (already has 3 v1 attempts)
    AttemptSpec(DEFAULT_STUDENT, "linear-two-step", True, ((1, "3*x=12"), (2, "x=4")), days_ago=18.0),
    AttemptSpec(DEFAULT_STUDENT, "linear-both-sides", True, ((1, "3*x+2=11"), (2, "3*x=9"), (3, "x=3")), days_ago=12.0),
    AttemptSpec(DEFAULT_STUDENT, "stack-quad-irrational", False, ((1, "x=sqrt(2)"),), days_ago=0.7),
    AttemptSpec(DEFAULT_STUDENT, "stack-abs-1", False, ((1, "x=8"),), days_ago=0.4),

    # binh.tran (already has 3 v1 attempts)
    AttemptSpec("binh.tran@student.mathcdt.dev", "linear-two-step", True, ((1, "3*x=12"), (2, "x=4")), days_ago=19.0),
    AttemptSpec("binh.tran@student.mathcdt.dev", "poly-expand-square", True, ((1, "x^2+2*x+1"),), days_ago=14.0),
    AttemptSpec("binh.tran@student.mathcdt.dev", "stack-rational-1", False, ((1, "x=1"),), days_ago=0.6),
    AttemptSpec("binh.tran@student.mathcdt.dev", "poly-factor-diff-squares", False, ((1, "(x-2)^2"),), days_ago=0.3),

    # em.hoang (already has 2 v1 attempts)
    AttemptSpec("em.hoang@student.mathcdt.dev", "linear-two-step", True, ((1, "3*x=12"), (2, "x=4")), days_ago=21.0),
    AttemptSpec("em.hoang@student.mathcdt.dev", "linear-distribute", True, ((1, "2*x+6=10"), (2, "2*x=4"), (3, "x=2")), days_ago=17.0),
    AttemptSpec("em.hoang@student.mathcdt.dev", "poly-expand-square", True, ((1, "x^2+2*x+1"),), days_ago=11.0),
    AttemptSpec("em.hoang@student.mathcdt.dev", "stack-ineq-quad", False, ((1, "x>=2 or x<=-2"),), days_ago=0.5),

    # minh.truong (already has 2 v1 attempts)
    AttemptSpec("minh.truong@student.mathcdt.dev", "linear-one-step-add", True, ((1, "x=5"),), days_ago=23.0),
    AttemptSpec("minh.truong@student.mathcdt.dev", "linear-distribute", True, ((1, "2*x+6=10"), (2, "2*x=4"), (3, "x=2")), days_ago=18.0),
    AttemptSpec("minh.truong@student.mathcdt.dev", "geom-pythagoras-pos", True, ((1, "c^2=25"), (2, "c=5")), days_ago=9.0),
    AttemptSpec("minh.truong@student.mathcdt.dev", "stack-system-2", False, ((1, "x=3 and y=1"),), days_ago=0.5),

    # nam.phan (already has 2 v1 attempts)
    AttemptSpec("nam.phan@student.mathcdt.dev", "linear-one-step-add", True, ((1, "x=5"),), days_ago=24.0),
    AttemptSpec("nam.phan@student.mathcdt.dev", "linear-two-step", True, ((1, "3*x=12"), (2, "x=4")), days_ago=19.0),
    AttemptSpec("nam.phan@student.mathcdt.dev", "poly-factor-diff-squares", True, ((1, "(x-2)*(x+2)"),), days_ago=10.0),
    AttemptSpec("nam.phan@student.mathcdt.dev", "geom-circle-area", False, ((1, "S=10*pi"),), days_ago=1.0),
    AttemptSpec("nam.phan@student.mathcdt.dev", "seq-arithmetic-term", False, ((1, "u_n=32"),), days_ago=0.4),

    # =========================================================================
    # NHÓM D (Khá / Đang mở rộng chuyên đề THPT)
    # =========================================================================
    # nga.dinh: Calculus (derivative & integral)
    AttemptSpec("nga.dinh@student.mathcdt.dev", "linear-both-sides", True, ((1, "3*x+2=11"), (2, "3*x=9"), (3, "x=3")), days_ago=21.0),
    AttemptSpec("nga.dinh@student.mathcdt.dev", "poly-expand-square", True, ((1, "x^2+2*x+1"),), days_ago=18.0),
    AttemptSpec("nga.dinh@student.mathcdt.dev", "calc-diff-poly", True, ((1, "3*x^2+6*x"),), days_ago=10.0),
    AttemptSpec("nga.dinh@student.mathcdt.dev", "calc-diff-quadratic", True, ((1, "8*x-3"),), days_ago=7.0),
    AttemptSpec("nga.dinh@student.mathcdt.dev", "calc-diff-product", False, ((1, "2*x*sin(x)"),), days_ago=1.5),
    AttemptSpec("nga.dinh@student.mathcdt.dev", "calc-int-poly", False, ((1, "x^3+c"),), days_ago=0.5),

    # ngoc.huynh: Sets, Vectors, Trig integral (already has vec-add-2d v1)
    AttemptSpec("ngoc.huynh@student.mathcdt.dev", "linear-distribute", True, ((1, "2*x+6=10"), (2, "2*x=4"), (3, "x=2")), days_ago=20.0),
    AttemptSpec("ngoc.huynh@student.mathcdt.dev", "set-union-basic", True, ((1, "{1,2,3}"),), days_ago=14.0),
    AttemptSpec("ngoc.huynh@student.mathcdt.dev", "set-intersection-basic", True, ((1, "{2,3}"),), days_ago=11.0),
    AttemptSpec("ngoc.huynh@student.mathcdt.dev", "vec-dot-2d", False, ((1, "7"),), days_ago=1.2),
    AttemptSpec("ngoc.huynh@student.mathcdt.dev", "calc-int-trig", False, ((1, "x^2-sin(x)+c"),), days_ago=0.4),

    # nhung.cao: Exp-Log & Arithmetic Sequence System
    AttemptSpec("nhung.cao@student.mathcdt.dev", "linear-two-step", True, ((1, "3*x=12"), (2, "x=4")), days_ago=22.0),
    AttemptSpec("nhung.cao@student.mathcdt.dev", "linear-fraction", True, ((1, "x/2=3"), (2, "x=6")), days_ago=17.0),
    AttemptSpec("nhung.cao@student.mathcdt.dev", "exp-basic-1", True, ((1, "2^x=2^3"), (2, "x=3")), days_ago=10.0),
    AttemptSpec("nhung.cao@student.mathcdt.dev", "exp-linear-1", True, ((1, "2*x-1=3"), (2, "2*x=4"), (3, "x=2")), days_ago=6.0),
    AttemptSpec("nhung.cao@student.mathcdt.dev", "log-base2-1", False, ((1, "x=9"),), days_ago=1.0),
    AttemptSpec("nhung.cao@student.mathcdt.dev", "seq-arithmetic-system", False, ((1, "u_1=5 and d=3"),), days_ago=0.5),

    # phong.trinh: Number theory & Radicals
    AttemptSpec("phong.trinh@student.mathcdt.dev", "linear-both-sides", True, ((1, "3*x+2=11"), (2, "3*x=9"), (3, "x=3")), days_ago=21.0),
    AttemptSpec("phong.trinh@student.mathcdt.dev", "num-fraction-add", True, ((1, "5/6"),), days_ago=16.0),
    AttemptSpec("phong.trinh@student.mathcdt.dev", "num-gcd-basic", True, ((1, "12"),), days_ago=12.0),
    AttemptSpec("phong.trinh@student.mathcdt.dev", "num-lcm-basic", True, ((1, "36"),), days_ago=9.0),
    AttemptSpec("phong.trinh@student.mathcdt.dev", "rad-simplify-8", False, ((1, "4*sqrt(2)"),), days_ago=2.0),
    AttemptSpec("phong.trinh@student.mathcdt.dev", "rad-rationalize-2", False, ((1, "sqrt(2)"),), days_ago=1.0),
    AttemptSpec("phong.trinh@student.mathcdt.dev", "rad-combine-basic", False, ((1, "sqrt(10)"),), days_ago=0.3),

    # phuong.luong: Combinatorics & Probability
    AttemptSpec("phuong.luong@student.mathcdt.dev", "linear-distribute", True, ((1, "2*x+6=10"), (2, "2*x=4"), (3, "x=2")), days_ago=20.0),
    AttemptSpec("phuong.luong@student.mathcdt.dev", "poly-factor-diff-squares", True, ((1, "(x-2)*(x+2)"),), days_ago=14.0),
    AttemptSpec("phuong.luong@student.mathcdt.dev", "comb-factorial-5", True, ((1, "120"),), days_ago=8.0),
    AttemptSpec("phuong.luong@student.mathcdt.dev", "comb-choose-10-3", False, ((1, "720"),), days_ago=1.3),
    AttemptSpec("phuong.luong@student.mathcdt.dev", "comb-prob-basic", False, ((1, "9/2"),), days_ago=0.4),

    # =========================================================================
    # NHÓM E (Giỏi / Sẵn sàng thử thách nâng cao — difficulty 3 + multi-topic)
    # =========================================================================
    # an.nguyen (already has 5 v1 attempts)
    AttemptSpec("an.nguyen@student.mathcdt.dev", "linear-multistep-distribute-both", True, ((1, "3*x-6=2*x+8"), (2, "x=14")), days_ago=9.0),
    AttemptSpec("an.nguyen@student.mathcdt.dev", "linear-multistep-combine", True, ((1, "6*x+15-2*x=3"), (2, "4*x=-12"), (3, "x=-3")), days_ago=7.0),
    AttemptSpec("an.nguyen@student.mathcdt.dev", "stack-system-2", True, ((1, "x=3 and y=2"),), days_ago=3.0),
    AttemptSpec("an.nguyen@student.mathcdt.dev", "stack-ineq-quad", True, ((1, "x>=-2 and x<=2"),), days_ago=2.0),
    AttemptSpec("an.nguyen@student.mathcdt.dev", "calc-diff-product", True, ((1, "2*x*sin(x)+x^2*cos(x)"),), days_ago=0.5),

    # ha.vo (already has 4 v1 attempts)
    AttemptSpec("ha.vo@student.mathcdt.dev", "linear-multistep-fractions", True, ((1, "x-1+4*x=14"), (2, "5*x=15"), (3, "x=3")), days_ago=9.0),
    AttemptSpec("ha.vo@student.mathcdt.dev", "linear-multistep-zero", True, ((1, "6*x+12=4*x+12"), (2, "2*x=0"), (3, "x=0")), days_ago=7.0),
    AttemptSpec("ha.vo@student.mathcdt.dev", "stack-quad-irrational", True, ((1, "x=sqrt(2) or x=-sqrt(2)"),), days_ago=3.5),
    AttemptSpec("ha.vo@student.mathcdt.dev", "log-base2-1", True, ((1, "x=8"),), days_ago=2.0),
    AttemptSpec("ha.vo@student.mathcdt.dev", "calc-int-poly", True, ((1, "x^3/3+c"),), days_ago=0.5),

    # quang.mai: 8 completed across topics
    AttemptSpec("quang.mai@student.mathcdt.dev", "linear-both-sides", True, ((1, "3*x+2=11"), (2, "3*x=9"), (3, "x=3")), days_ago=24.0),
    AttemptSpec("quang.mai@student.mathcdt.dev", "linear-multistep-distribute-both", True, ((1, "3*x-6=2*x+8"), (2, "x=14")), days_ago=20.0),
    AttemptSpec("quang.mai@student.mathcdt.dev", "poly-factor-monic-plus", True, ((1, "(x+2)*(x+6)"),), days_ago=16.0),
    AttemptSpec("quang.mai@student.mathcdt.dev", "stack-abs-1", True, ((1, "x=8 or x=-2"),), days_ago=12.0),
    AttemptSpec("quang.mai@student.mathcdt.dev", "stack-rational-1", True, ((1, "x=3/2"),), days_ago=8.0),
    AttemptSpec("quang.mai@student.mathcdt.dev", "rad-combine-basic", True, ((1, "3*sqrt(2)"),), days_ago=4.0),
    AttemptSpec("quang.mai@student.mathcdt.dev", "calc-diff-poly", True, ((1, "3*x^2+6*x"),), days_ago=2.0),
    AttemptSpec("quang.mai@student.mathcdt.dev", "vec-dot-2d", True, ((1, "11"),), days_ago=0.6),

    # son.chu: 8 completed across topics
    AttemptSpec("son.chu@student.mathcdt.dev", "linear-distribute-neg", True, ((1, "-3*x+12=18"), (2, "-3*x=6"), (3, "x=-2")), days_ago=25.0),
    AttemptSpec("son.chu@student.mathcdt.dev", "linear-multistep-combine", True, ((1, "6*x+15-2*x=3"), (2, "4*x=-12"), (3, "x=-3")), days_ago=21.0),
    AttemptSpec("son.chu@student.mathcdt.dev", "poly-expand-conjugates-7", True, ((1, "x^2-49"),), days_ago=17.0),
    AttemptSpec("son.chu@student.mathcdt.dev", "num-prime-factor-360", True, ((1, "2^3*3^2*5"),), days_ago=13.0),
    AttemptSpec("son.chu@student.mathcdt.dev", "comb-choose-10-3", True, ((1, "120"),), days_ago=9.0),
    AttemptSpec("son.chu@student.mathcdt.dev", "comb-prob-basic", True, ((1, "2/9"),), days_ago=5.0),
    AttemptSpec("son.chu@student.mathcdt.dev", "calc-int-trig", True, ((1, "x^2+sin(x)+c"),), days_ago=2.5),
    AttemptSpec("son.chu@student.mathcdt.dev", "set-intersection-basic", True, ((1, "{2,3}"),), days_ago=0.7),

    # =========================================================================
    # NHÓM F (Nghỉ học 2-3 tuần — 3 em còn lại cold-start 0 bài)
    # =========================================================================
    AttemptSpec("trang.ton@student.mathcdt.dev", "linear-one-step-add", True, ((1, "x=5"),), days_ago=24.0),
    AttemptSpec("trang.ton@student.mathcdt.dev", "linear-two-step", False, ((1, "3*x=2"),), days_ago=22.0),
    AttemptSpec("tuan.ha@student.mathcdt.dev", "linear-one-step-sub", True, ((1, "x=-5"),), days_ago=21.0),
    AttemptSpec("tuan.ha@student.mathcdt.dev", "poly-expand-square", False, ((1, "x^2+1"),), days_ago=19.0),
    AttemptSpec("yen.chau@student.mathcdt.dev", "linear-distribute", True, ((1, "2*x+6=10"), (2, "2*x=4"), (3, "x=2")), days_ago=20.0),
    AttemptSpec("yen.chau@student.mathcdt.dev", "linear-both-sides", False, ((1, "3*x+2=11"),), days_ago=18.0),
)
