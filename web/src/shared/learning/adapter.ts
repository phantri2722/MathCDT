import type { Assignment, AssignmentResponse, Attempt, AttemptResponse, AttemptSummary, AttemptSummaryResponse, CheckResponse, Exercise, ExerciseResponse, ExerciseWithProgress, ProblemKind, StepRevision, StepStatus } from "./types";

export const DIFFICULTY_RANK_LABELS: Record<number, string> = {
  1: "Rất cơ bản",
  2: "Cơ bản",
  3: "Trung bình",
  4: "Khá",
  5: "Nâng cao",
};

export function formatDifficultyRank(rank: number | null | undefined): string | null {
  if (rank == null) return null;
  return DIFFICULTY_RANK_LABELS[rank] ?? `Mức ${rank}`;
}

export function exerciseCoverGroup(problemKind: ProblemKind): "algebra" | "calculus" | "arithmetic" {
  if (problemKind === "equation") return "algebra";
  if (problemKind === "derivative" || problemKind === "integral" || problemKind === "vector" || problemKind === "set") {
    return "calculus";
  }
  return "arithmetic";
}

export const PROBLEM_KIND_LABELS: Record<ProblemKind, string> = {
  equation: "Giải phương trình",
  evaluate: "Tính giá trị biểu thức",
  expand: "Khai triển / rút gọn đa thức",
  factor: "Phân tích đa thức thành nhân tử",
  prime_factor: "Phân tích thừa số nguyên tố",
  derivative: "Tính đạo hàm",
  integral: "Tìm nguyên hàm",
  vector: "Vectơ và tọa độ",
  set: "Phép toán tập hợp",
};

export const PROBLEM_KIND_HINTS: Record<ProblemKind, string> = {
  equation: "Nhập từng bước biến đổi tương đương (hỗ trợ biến từ đề bài, căn, trị tuyệt đối, bất phương trình, mũ, ln, lg, logbase).",
  evaluate: "Nhập từng bước rút gọn đến giá trị cuối cùng (hỗ trợ phân số, căn thức, pi, gcd(a,b), lcm(a,b), C(n,k)/binomial(n,k), n!).",
  expand: "Nhập từng bước biến đổi cho đến khi đa thức được khai triển và rút gọn hoàn toàn.",
  factor: "Nhập từng bước biến đổi cho đến khi đa thức được phân tích thành tích các nhân tử.",
  prime_factor: "Viết tích các thừa số nguyên tố (vd: 2^3*3^2*5 hoặc 2*2*2*3*3*5; không viết dấu '=' ở đầu dòng).",
  derivative: "Nhập đáp án đạo hàm cuối cùng (vd: 2*x*sin(x) + x^2*cos(x)).",
  integral: "Nhập đáp án nguyên hàm cuối cùng và nhớ cộng hằng số c (vd: x^3/3 + c).",
  vector: "Nhập kết quả cuối cùng dạng vectơ [a, b] hoặc một số (vd: [4, 6] hoặc 11).",
  set: "Nhập kết quả cuối cùng dạng tập hợp {a, b, c} (vd: {1, 2, 3}).",
};

export const STEP_STATUS_LABELS: Record<StepStatus, string> = {
  valid: "Hợp lệ",
  invalid: "Chưa tương đương",
  unsupported: "Chưa hỗ trợ",
  check_failed: "Chưa kiểm tra được",
  pending: "Đang kiểm tra",
  outdated: "Chưa có kết quả hiện tại",
};

export const STEP_STATUS_TONES: Record<StepStatus, "success" | "danger" | "warning" | "neutral"> = {
  valid: "success",
  invalid: "danger",
  unsupported: "warning",
  check_failed: "warning",
  pending: "neutral",
  outdated: "neutral",
};

export function stepSubmissionLabel(kind: ProblemKind): string {
  if (kind === "equation") return "Phương trình đã gửi";
  if (isFinalAnswerKind(kind)) return "Đáp án đã gửi";
  return "Biểu thức đã gửi";
}

export const PROBLEM_KIND_INPUT_GUIDES: Record<ProblemKind, { summary: string; quickHint: string; details: string }> = {
  equation: {
    summary: "Cách nhập phương trình & ký hiệu được hỗ trợ",
    quickHint: "Dùng bàn phím 2 tab (Cơ bản / Hàm & Ký hiệu) hoặc gõ *, sqrt(...), abs(...), ln(...), lg(...), logbase(x,b), and, or",
    details: "Hỗ trợ biến từ đề bài (như x, y, u_n), lũy thừa nguyên 0–10 hoặc mũ biến trên cơ số hằng (2^x, e^x), hằng số pi, e, sqrt(...), abs(...), ln(...), lg(...), logbase(x, b), quan hệ = < > <= >= và and / or.",
  },
  evaluate: {
    summary: "Cách nhập biểu thức tính giá trị được hỗ trợ",
    quickHint: "Dùng bàn phím 2 tab hoặc gõ phân số a/b, sqrt(...), pi, gcd(a,b), lcm(a,b), C(n,k), n!",
    details: "Hỗ trợ số nguyên, phân số, căn thức sqrt(...), hằng số pi, trị tuyệt đối abs(...), gcd(a,b), lcm(a,b), C(n,k)/binomial(n,k), giai thừa n! (0–20) và gán <biến> = <biểu_thức>.",
  },
  expand: {
    summary: "Cách nhập đa thức khai triển được hỗ trợ",
    quickHint: "Dùng dấu * cho phép nhân (vd: 2*x^2 + 3*x) và bàn phím 2 tab",
    details: "Hỗ trợ biến từ đề bài, phép cộng/trừ/nhân, lũy thừa nguyên 0–10, abs(...), pi. Luôn viết dấu * tường minh giữa các thừa số (vd: 2*x thay vì 2x).",
  },
  factor: {
    summary: "Cách nhập phân tích nhân tử được hỗ trợ",
    quickHint: "Viết tích các nhân tử có dấu * tường minh (vd: (x - 2)*(x + 2))",
    details: "Hỗ trợ biểu thức một biến với phép cộng/trừ/nhân, lũy thừa nguyên 0–10, abs(...), pi. Viết rõ dấu * giữa các nhân tử, ví dụ x*(x + 1).",
  },
  prime_factor: {
    summary: "Cách nhập thừa số nguyên tố được hỗ trợ",
    quickHint: "Chỉ viết tích các thừa số nguyên tố (vd: 2^3*3^2*5), không viết dấu '='",
    details: "Chỉ nhận tích các số nguyên dương với toán tử *, ^ (số mũ tới 20) và dấu ngoặc; không viết dấu '=' ở đầu dòng.",
  },
  derivative: {
    summary: "Cách nhập đáp án đạo hàm được hỗ trợ",
    quickHint: "Nhập trực tiếp kết quả đạo hàm bằng bàn phím 2 tab hoặc sin, cos, tan, exp, ln, sqrt",
    details: "Chấm đáp án cuối trực tiếp. Hỗ trợ một biến, sin(...), cos(...), tan(...), exp(...), ln(...), sqrt(...), abs(...), hằng số pi, e và lũy thừa nguyên 0–10.",
  },
  integral: {
    summary: "Cách nhập đáp án nguyên hàm được hỗ trợ",
    quickHint: "Nhập nguyên hàm cuối cùng và nhớ cộng hằng số c (vd: x^3/3 + c)",
    details: "Chấm đáp án cuối trực tiếp. Hỗ trợ một biến, sin(...), cos(...), tan(...), exp(...), ln(...), sqrt(...), abs(...), hằng số pi, e và bắt buộc cộng hằng số + c.",
  },
  vector: {
    summary: "Cách nhập kết quả vectơ được hỗ trợ",
    quickHint: "Dùng tab Hàm & Ký hiệu để chèn [ ] hoặc gõ [a, b], phép cộng/trừ/tích vô hướng",
    details: "Chấm đáp án cuối dạng vectơ [a, b] hoặc một số vô hướng; hỗ trợ sqrt(...), abs(...), pi và toán tử +, -, . (tích vô hướng).",
  },
  set: {
    summary: "Cách nhập kết quả tập hợp được hỗ trợ",
    quickHint: "Dùng tab Hàm & Ký hiệu để chèn { }, ∪, ∩ hoặc gõ {1, 2, 3}",
    details: "Chấm đáp án cuối dạng tập hợp {a, b, c}; hỗ trợ các phép toán union(...), intersection(...), setdifference(...).",
  },
};

export function isFinalAnswerKind(kind: ProblemKind): boolean {
  return kind === "derivative" || kind === "integral" || kind === "vector" || kind === "set";
}

/** The checker supports lower-case x. Only equation submission calls this helper. */
export function canonicalizeEquationInput(equation: string): string {
  return equation.trim().replace(/X/g, "x");
}

const metadata: Record<string, Pick<Exercise, "code" | "title" | "topic" | "kind" | "description">> = {
  "linear-distribute": { code: "PT01", title: "Phương trình có dấu ngoặc", topic: "Phương trình bậc nhất", kind: "Phân phối", description: "Vận dụng tính chất phân phối và các phép biến đổi tương đương để tìm x." },
  "linear-two-step": { code: "PT02", title: "Phương trình hai bước", topic: "Phương trình bậc nhất", kind: "Hai bước", description: "Thực hiện các phép toán ngược để đưa phương trình về dạng x bằng một số." },
  "linear-both-sides": { code: "PT03", title: "Ẩn xuất hiện ở cả hai vế", topic: "Phương trình bậc nhất", kind: "Ẩn ở hai vế", description: "Thu gọn các số hạng chứa ẩn và số hạng tự do ở hai vế của phương trình." },
  "linear-fraction": { code: "PT04", title: "Phương trình có phân số", topic: "Phương trình bậc nhất", kind: "Phân số", description: "Vận dụng các phép biến đổi tương đương với hệ số và mẫu số không đổi." },
};

const seededTitlePrefixes: [string, string][] = [
  ["linear-one-step-add", "Phương trình một bước (cộng)"],
  ["linear-one-step-sub", "Phương trình một bước (trừ)"],
  ["linear-one-step-zero", "Phương trình một bước (bằng 0)"],
  ["linear-one-step-fraction", "Phương trình một bước (chia hết / phân số)"],
  ["linear-one-step-neg-fraction", "Phương trình một bước (hệ số âm)"],
  ["linear-one-step", "Phương trình một bước"],
  ["linear-two-step", "Phương trình bậc nhất hai bước"],
  ["linear-distribute", "Phương trình bậc nhất có dấu ngoặc"],
  ["linear-both-sides", "Phương trình có ẩn ở cả hai vế"],
  ["linear-fraction", "Phương trình bậc nhất có phân số"],
  ["linear-decimal", "Phương trình bậc nhất có số thập phân"],
  ["linear-multistep", "Phương trình bậc nhất nhiều bước"],
  ["linear-special-empty", "Phương trình đặc biệt (vô nghiệm)"],
  ["linear-special-allreal", "Phương trình đặc biệt (vô số nghiệm)"],
  ["stack-quad-irrational", "Phương trình bậc hai nghiệm vô tỉ"],
  ["stack-rational", "Phương trình hữu tỉ chứa ẩn ở mẫu"],
  ["stack-abs", "Phương trình chứa giá trị tuyệt đối"],
  ["stack-ineq-quad", "Bất phương trình bậc hai"],
  ["stack-system", "Hệ phương trình bậc nhất hai ẩn"],
  ["geom-circle-area", "Tính diện tích hình tròn"],
  ["geom-pythagoras", "Tính độ dài theo định lý Pythagore"],
  ["seq-arithmetic-term", "Tìm số hạng cấp số cộng"],
  ["seq-arithmetic-system", "Tìm số hạng đầu và công sai"],
  ["num-fraction", "Tính giá trị biểu thức phân số"],
  ["num-gcd", "Tìm ước chung lớn nhất"],
  ["num-lcm", "Tìm bội chung nhỏ nhất"],
  ["num-prime-factor", "Phân tích thành thừa số nguyên tố"],
  ["poly-expand", "Khai triển và rút gọn đa thức"],
  ["poly-factor", "Phân tích đa thức thành nhân tử"],
  ["rad-simplify", "Rút gọn biểu thức chứa căn"],
  ["rad-rationalize", "Trục căn thức ở mẫu"],
  ["rad-combine", "Cộng trừ căn thức đồng dạng"],
  ["comb-choose", "Tính số tổ hợp"],
  ["comb-factorial", "Tính giá trị giai thừa"],
  ["comb-prob", "Tính xác suất bằng tổ hợp"],
  ["exp-", "Giải phương trình mũ"],
  ["log-", "Giải phương trình logarit"],
  ["calc-diff", "Tính đạo hàm hàm số"],
  ["calc-int", "Tìm nguyên hàm hàm số"],
  ["vec-add", "Cộng hai vectơ"],
  ["vec-dot", "Tính tích vô hướng hai vectơ"],
  ["set-union", "Tìm hợp của hai tập hợp"],
  ["set-intersection", "Tìm giao của hai tập hợp"],
  ["adaptive-quadratic-equation", "Luyện tập: Phương trình bậc hai"],
  ["adaptive-rational-equation", "Luyện tập: Phương trình chứa ẩn ở mẫu"],
  ["adaptive-absolute-value-equation", "Luyện tập: Phương trình trị tuyệt đối"],
  ["adaptive-inequality-solution-set", "Luyện tập: Tập nghiệm bất phương trình"],
  ["adaptive-linear-system", "Luyện tập: Hệ phương trình bậc nhất"],
  ["adaptive-pythagorean-length", "Luyện tập: Định lý Pythagore"],
  ["adaptive-arithmetic-sequence-system", "Luyện tập: Hệ cấp số cộng"],
  ["adaptive-arithmetic-sequence-term", "Luyện tập: Số hạng cấp số cộng"],
  ["adaptive-exponential-equation", "Luyện tập: Phương trình mũ"],
  ["adaptive-circle-area", "Luyện tập: Diện tích hình tròn"],
  ["adaptive-fraction-arithmetic", "Luyện tập: Biểu thức phân số"],
  ["adaptive-greatest-common-divisor", "Luyện tập: Ước chung lớn nhất"],
  ["adaptive-least-common-multiple", "Luyện tập: Bội chung nhỏ nhất"],
  ["adaptive-radical-simplification", "Luyện tập: Rút gọn căn thức"],
  ["adaptive-radical-rationalization", "Luyện tập: Trục căn thức ở mẫu"],
  ["adaptive-radical-combination", "Luyện tập: Cộng trừ căn đồng dạng"],
  ["adaptive-combination-count", "Luyện tập: Tính số tổ hợp"],
  ["adaptive-factorial-evaluation", "Luyện tập: Tính giai thừa"],
  ["adaptive-combination-probability", "Luyện tập: Xác suất bằng tổ hợp"],
  ["adaptive-prime-factorization", "Luyện tập: Phân tích thừa số nguyên tố"],
  ["adaptive-polynomial-derivative", "Luyện tập: Đạo hàm đa thức"],
  ["adaptive-product-rule-derivative", "Luyện tập: Đạo hàm của tích"],
  ["adaptive-polynomial-antiderivative", "Luyện tập: Nguyên hàm đa thức"],
  ["adaptive-trigonometric-antiderivative", "Luyện tập: Nguyên hàm lượng giác"],
  ["adaptive-vector-addition", "Luyện tập: Cộng vectơ"],
  ["adaptive-vector-dot-product", "Luyện tập: Tích vô hướng vectơ"],
  ["adaptive-set-union", "Luyện tập: Hợp hai tập hợp"],
  ["adaptive-set-intersection", "Luyện tập: Giao hai tập hợp"],
];

/** Resolves a human-readable Vietnamese title for a seeded, custom, or arbitrary exercise key. */
export function resolveExerciseTitle(exerciseKey: string, problemKind?: ProblemKind, assumePos?: boolean): string {
  if (Object.hasOwn(metadata, exerciseKey)) {
    return metadata[exerciseKey].title;
  }
  const match = seededTitlePrefixes.find(([prefix]) =>
    exerciseKey === prefix || exerciseKey.startsWith(`${prefix}-`) || exerciseKey.startsWith(prefix)
  );
  if (match) {
    const suffix = exerciseKey.slice(match[0].length).replace(/^-/, "");
    const numeric = /^\d+$/.test(suffix) ? ` #${suffix}` : "";
    return `${match[1]}${numeric}`;
  }
  if (/^custom-[a-z0-9_-]+-[0-9a-f]{6,}$/i.test(exerciseKey)) {
    const kindTitle = problemKind === "equation" && assumePos
      ? "Giải phương trình (ẩn dương)"
      : problemKind
        ? PROBLEM_KIND_LABELS[problemKind]
        : null;
    return kindTitle ? `Bài tập tự tạo · ${kindTitle}` : "Bài tập tự tạo";
  }
  return `Bài tập ${exerciseKey}`;
}

export function adaptExercise(response: ExerciseResponse, summaries: AttemptSummaryResponse[] = []): ExerciseWithProgress {
  const problemKind: ProblemKind = response.problem_kind ?? "equation";
  const assumePos = response.assume_pos ?? false;
  const statement = response.statement ?? null;
  const kindLabel = problemKind === "equation" && assumePos
    ? "Giải phương trình (ẩn dương)"
    : PROBLEM_KIND_LABELS[problemKind];
  const info = Object.hasOwn(metadata, response.exercise_key) ? { ...metadata[response.exercise_key], kind: kindLabel } : {
    code: response.exercise_key,
    title: resolveExerciseTitle(response.exercise_key, problemKind, assumePos),
    topic: kindLabel,
    kind: kindLabel,
    description: statement || PROBLEM_KIND_HINTS[problemKind],
  };
  return {
    ...info,
    id: response.id,
    key: response.exercise_key,
    equation: response.equation_text,
    problemKind,
    assumePos,
    statement,
    authorId: response.author_id ?? null,
    visibility: response.visibility ?? "public",
    difficultyRank: response.difficulty_rank ?? null,
    primarySkillKey: response.primary_skill_key ?? null,
    primarySkillName: response.primary_skill_name ?? null,
    status: response.completed ? "completed" : response.has_attempt ? "in_progress" : "not_started",
    hasAttempt: response.has_attempt,
    openAttemptId: summaries.find(attempt => attempt.exercise_id === response.id && !attempt.completed)?.id,
    completedAttemptId: summaries.find(attempt => attempt.exercise_id === response.id && attempt.completed)?.id,
  };
}

export function adaptAssignment(response: AssignmentResponse): Assignment {
  return {
    id: response.id,
    exerciseId: response.exercise_id,
    exerciseKey: response.exercise_key,
    equation: response.equation_text,
    problemKind: response.problem_kind ?? "equation",
    assumePos: response.assume_pos ?? false,
    statement: response.statement ?? null,
    visibility: response.visibility ?? "assigned",
    studentId: response.student_id,
    studentEmail: response.student_email,
    assignedBy: response.assigned_by ?? null,
    assignedByEmail: response.assigned_by_email ?? null,
    note: response.note ?? null,
    dueAt: response.due_at ?? null,
    assignedAt: response.assigned_at,
    status: response.completed ? "completed" : response.has_attempt ? "in_progress" : "not_started",
    hasAttempt: response.has_attempt,
    completed: response.completed,
    openAttemptId: response.open_attempt_id ?? null,
    completedAttemptId: response.completed_attempt_id ?? null,
  };
}

export function adaptSummary(response: AttemptSummaryResponse): AttemptSummary {
  return {
    id: response.id,
    exerciseId: response.exercise_id,
    originalEquation: response.original_equation,
    problemKind: response.problem_kind ?? "equation",
    assumePos: response.assume_pos ?? false,
    statement: response.statement ?? null,
    stateVersion: response.state_version,
    completed: response.completed,
    updatedAt: response.updated_at ?? null,
  };
}

const viDateTimeFormatter = new Intl.DateTimeFormat("vi-VN", {
  dateStyle: "medium",
  timeStyle: "short",
});

export function formatRelativeTimeVi(
  iso: string | null | undefined,
  nowMs: number | null,
): { label: string; title: string } | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  const title = viDateTimeFormatter.format(date);
  if (nowMs === null) {
    return { label: title, title };
  }
  const diffMs = nowMs - date.getTime();
  if (diffMs >= -60_000 && diffMs < 60_000) {
    return { label: "Vừa xong", title };
  }
  if (diffMs >= 60_000 && diffMs < 3_600_000) {
    return { label: `${Math.floor(diffMs / 60_000)} phút trước`, title };
  }
  if (diffMs >= 3_600_000 && diffMs < 86_400_000) {
    return { label: `${Math.floor(diffMs / 3_600_000)} giờ trước`, title };
  }
  if (diffMs >= 86_400_000 && diffMs < 7 * 86_400_000) {
    return { label: `${Math.floor(diffMs / 86_400_000)} ngày trước`, title };
  }
  return { label: title, title };
}

function outcome(check: CheckResponse | undefined): StepStatus {
  if (!check) return "outdated";
  return ["valid", "invalid", "unsupported", "check_failed"].includes(check.outcome) ? check.outcome as StepStatus : "outdated";
}
function compareIds(left: string, right: string) {
  // Decimal BIGINT ordering without losing precision through Number.
  return left.length === right.length ? left.localeCompare(right) : left.length - right.length;
}

export function adaptAttempt(response: AttemptResponse, exerciseId: string): Attempt {
  const byStep = new Map(response.steps.map(step => [step.id, step]));
  const byCheck = new Map(response.checks.map(check => [check.id, check]));
  if (response.current_path.step_ids.length !== response.current_path.check_ids.length) throw new Error("Máy chủ trả về đường kiểm tra không khớp với các bước giải.");
  const steps = response.current_path.step_ids.map((stepId, index) => {
    const step = byStep.get(stepId);
    if (!step || step.position !== index + 1) throw new Error("Máy chủ trả về thứ tự bước giải không hợp lệ.");
    const predecessorId = index === 0 ? null : response.current_path.step_ids[index - 1];
    const checkId = response.current_path.check_ids[index];
    const candidate = checkId === null ? undefined : byCheck.get(checkId);
    const check = candidate?.step_id === step.id && candidate.predecessor_step_id === predecessorId ? candidate : undefined;
    const revisions: StepRevision[] = response.steps.filter(revision => revision.position === step.position && !revision.removed).sort((a, b) => a.revision_number - b.revision_number).map(revision => {
      const checks = response.checks.filter(result => result.step_id === revision.id).sort((a, b) => compareIds(a.id, b.id));
      // Historical feedback remains tied to the exact server check, never copied from the new revision.
      const historical = revision.id === step.id ? check : checks.at(-1);
      return { id: revision.id, equation: revision.equation_text, revision: revision.revision_number, status: outcome(historical), feedback: historical?.feedback || (historical ? "" : "Kết quả chưa có hoặc không còn khớp với bước liền trước."), checkId: historical?.id ?? null, predecessorStepId: historical?.predecessor_step_id ?? null, checks };
    });
    return {
      id: step.id,
      position: step.position,
      equation: step.equation_text,
      revision: step.revision_number,
      status: outcome(check),
      feedback: check?.feedback || (check ? "" : "Kết quả chưa có hoặc không còn khớp với bước liền trước."),
      checkId: check?.id ?? null,
      predecessorStepId: predecessorId,
      checks: response.checks.filter(result => result.step_id === step.id),
      revisions,
    };
  });
  return {
    id: response.id,
    exerciseId,
    originalEquation: response.original_equation,
    problemKind: response.problem_kind ?? "equation",
    assumePos: response.assume_pos ?? false,
    statement: response.statement ?? null,
    stateVersion: response.state_version,
    steps,
    completed: response.completed,
    started: true,
    allRevisions: response.steps,
    allChecks: response.checks,
  };
}
