import type { Assignment, AssignmentResponse, Attempt, AttemptResponse, AttemptSummary, AttemptSummaryResponse, CheckResponse, Exercise, ExerciseResponse, ExerciseWithProgress, ProblemKind, StepRevision, StepStatus } from "./types";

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

export function adaptExercise(response: ExerciseResponse, summaries: AttemptSummaryResponse[] = []): ExerciseWithProgress {
  const problemKind: ProblemKind = response.problem_kind ?? "equation";
  const assumePos = response.assume_pos ?? false;
  const statement = response.statement ?? null;
  const kindLabel = problemKind === "equation" && assumePos
    ? "Giải phương trình (ẩn dương)"
    : PROBLEM_KIND_LABELS[problemKind];
  const info = Object.hasOwn(metadata, response.exercise_key) ? metadata[response.exercise_key] : {
    code: response.exercise_key,
    title: `Bài tập ${response.exercise_key}`,
    topic: "Bài tập toán",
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
  };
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
